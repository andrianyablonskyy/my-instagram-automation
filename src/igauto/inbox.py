"""Reads comments and Direct messages, records who wrote, and sends the promised checklist.

Uses the Instagram API with Instagram Login (graph.instagram.com) and its own token,
IG_MESSAGING_TOKEN. The publishing token (Facebook Login) can't do this job: with Standard
Access that API only messages people who have a role on the Meta app.

It polls once a minute instead of using webhooks: Meta sends `comments` webhooks only to
apps with Advanced Access (App Review), and polling also catches up after downtime.

Rules for sending (see docs/autoreply.md):
* nothing is sent while the switch on /contacts is off (accounts are still recorded);
* one private reply per comment, within 7 days (Meta's limit); Direct within 24 hours;
* an event is claimed in the database before the request, so it is never answered twice.
"""

from __future__ import annotations

import hashlib
import logging
import os
import random
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import yaml

from .contacts import Contacts
from .graph import GraphClient, GraphError, refresh_long_lived_token

log = logging.getLogger("igauto.inbox")

HOST = "graph.instagram.com"
POLL_S = 60
FULL_SWEEP_S = 3600
ALWAYS_READ = 5                      # newest posts, read on every poll
COMMENT_WINDOW_S = 6.5 * 86400       # Meta allows 7 days
DM_WINDOW_S = 23 * 3600              # Meta allows 24 hours
REPEAT_S = 24 * 3600                 # same person, same checklist: once a day
MAX_ATTEMPTS = 10
MAX_BYTES = 1000                     # Meta's limit for a text message
TOKEN_REFRESH_S = 30 * 86400         # tokens live 60 days
COMMENT_FIELDS = ("id,text,timestamp,username,from,"
                  "replies.limit(50){id,text,timestamp,username,from}")


@dataclass
class Checklist:
    id: str
    title: str
    keywords: list[str]
    path: Path
    text: str           # final message, with the link


def normalize(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).lower()
    return re.findall(r"\w+", re.sub(r"[-‐‑–'ʼ’`]", "", text))


def matches(text: str, keywords: list[str]) -> bool:
    """A word starts with the keyword; 'чек-ліст' and 'чек ліст' count too."""
    words = normalize(text)
    words += [a + b for a, b in zip(words, words[1:])]
    keys = ["".join(normalize(str(k))) for k in keywords]
    return any(k and w.startswith(k) for w in words for k in keys)


def load_checklists(root: Path, base_url: str) -> list[Checklist]:
    path = root / "config" / "checklists.yml"
    if not path.is_file():
        return []
    out = []
    for c in (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("checklists") or []:
        file = root / c["file"]
        if not file.is_file():
            log.warning("Checklist %s: %s is missing, its keyword gets no answer", c["id"], c["file"])
            continue
        link = f"{base_url.rstrip('/')}/{c['file']}"
        text = str(c["dm_text"]).strip()
        text = text.replace("{link}", link) if "{link}" in text else f"{text}\n\n{link}"
        if len(text.encode()) > MAX_BYTES:
            log.error("Checklist %s: message is over %d bytes, its keyword gets no answer", c["id"], MAX_BYTES)
            continue
        out.append(Checklist(c["id"], c.get("title", c["id"]), c["keywords"], file, text))
    return out


def parse_time(value: str) -> float:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z").timestamp()


class Inbox:
    def __init__(self, client: GraphClient, contacts: Contacts, checklists: list[Checklist],
                 config: dict | None = None, clock: Callable[[], float] = time.time):
        config = config or {}
        self.client = client
        self.contacts = contacts
        self.checklists = {c.id: c for c in checklists}
        self.public_replies = config.get("public_replies") or []
        self.leads = config.get("leads") or []
        self.clock = clock
        self.me: dict[str, str] = {}
        self.errors: list[str] = []
        self.last_ok: float | None = None
        self._counts: dict[str, int] = {}
        self._threads: dict[str, str] = {}
        self._last_sweep = 0.0

    # ------------------------------------------------------------ one poll
    def poll(self) -> None:
        errors = []
        for step in (self._login, self.read_comments, self.read_messages, self.send_due):
            try:
                step()
            except Exception as exc:   # one odd answer must not stop the other steps
                log.warning("%s: %s", step.__name__, exc, exc_info=not isinstance(exc, GraphError))
                errors.append(str(exc) or type(exc).__name__)
                if step == self._login:
                    break
        self.errors = errors
        if not errors:
            self.last_ok = self.clock()

    def _login(self) -> None:
        if not self.me:
            info = self.client.get("me", fields="user_id,username")
            self.me = {"id": str(info.get("user_id", "")), "username": info["username"].lower()}
            log.info("Reading comments and messages of @%s", self.me["username"])

    def _mine(self, who: dict[str, Any]) -> bool:
        return (str(who.get("id") or "") == self.me["id"]
                or str(who.get("username") or "").lower() == self.me["username"])

    def _record(self, **event: Any) -> None:
        text = event["text"]
        checklist = next((c.id for c in self.checklists.values() if matches(text, c.keywords)), None)
        lead = next((x["label"] for x in self.leads if matches(text, x["keywords"])), None)
        self.contacts.record(checklist=checklist, lead=lead, **event)

    # ------------------------------------------------------------ reading
    def read_comments(self) -> None:
        now = self.clock()
        sweep = now - self._last_sweep >= FULL_SWEEP_S
        media = self.client.get("me/media", fields="id,permalink,comments_count", limit=50).get("data", [])
        for i, m in enumerate(media):
            count = m.get("comments_count", 0)
            if i >= ALWAYS_READ and not sweep and self._counts.get(m["id"]) == count:
                continue
            for c in self._all(f"{m['id']}/comments", fields=COMMENT_FIELDS, limit=50):
                replies = (c.get("replies") or {}).get("data", [])
                mine_at = max((parse_time(r["timestamp"]) for r in replies if self._mine(self._author(r))),
                              default=0.0)
                for x in [c, *replies]:
                    self._comment(x, m, mine_at > parse_time(x["timestamp"]))
            self._counts[m["id"]] = count
        if sweep:
            self._last_sweep = now

    def _all(self, path: str, max_pages: int = 20, **params: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for _ in range(max_pages):
            page = self.client.get(path, **params)
            out += page.get("data", [])
            paging = page.get("paging") or {}
            after = (paging.get("cursors") or {}).get("after")
            if not paging.get("next") or not after:
                break
            params["after"] = after
        return out

    @staticmethod
    def _author(c: dict[str, Any]) -> dict[str, Any]:
        who = c.get("from") or {}
        return {"id": who.get("id"), "username": who.get("username") or c.get("username")}

    def _comment(self, c: dict[str, Any], media: dict[str, Any], answered: bool) -> None:
        who = self._author(c)
        if not self._mine(who):
            self._record(event_id=c["id"], kind="comment", ig_id=who["id"], username=who["username"],
                         text=c.get("text") or "", at=parse_time(c["timestamp"]),
                         permalink=media.get("permalink"), answered=answered)

    def read_messages(self) -> None:
        threads = self.client.get("me/conversations", platform="instagram",
                                  fields="id,updated_time", limit=50).get("data", [])
        for t in threads:
            if self._threads.get(t["id"]) == t.get("updated_time"):
                continue
            data = self.client.get(t["id"], fields="messages.limit(20){id,created_time,from,to,message}")
            messages = (data.get("messages") or {}).get("data", [])
            mine_at = max((parse_time(m["created_time"]) for m in messages if self._mine(m.get("from") or {})),
                          default=0.0)
            for m in messages:
                who = m.get("from") or {}
                if self._mine(who):
                    continue
                at = parse_time(m["created_time"])
                self._record(event_id=m["id"], kind="dm", ig_id=who.get("id"), username=who.get("username"),
                             text=m.get("message") or "", at=at, answered=mine_at > at)
            self._threads[t["id"]] = t.get("updated_time", "")

    # ------------------------------------------------------------ sending
    def send_due(self) -> None:
        if not self.contacts.enabled:
            return
        for e in self.contacts.due(self.clock()):
            if not self.contacts.enabled:   # switched off in the middle of a batch
                return
            self._send(e)

    def _send(self, e: dict[str, Any]) -> None:
        now, done = self.clock(), self.contacts.finish
        checklist = self.checklists.get(e["checklist"])
        window = COMMENT_WINDOW_S if e["kind"] == "comment" else DM_WINDOW_S
        if now - e["at"] > window:
            return done(e["id"], "skipped", "Минув час, коли Instagram дозволяє відповісти")
        if checklist is None:
            return None     # file is not deployed (yet)
        if self.contacts.sent_recently(e["contact_id"], checklist.id, now - REPEAT_S):
            return done(e["id"], "skipped", "Чекліст уже надіслано цій людині")
        if e["kind"] == "dm" and not e["ig_id"]:
            return done(e["id"], "failed", "Instagram не передав id акаунта")
        if not self.contacts.claim(e["id"]):
            return None
        to = {"comment_id": e["id"]} if e["kind"] == "comment" else {"id": e["ig_id"]}
        try:
            self.client.post_json("me/messages", {"recipient": to, "message": {"text": checklist.text}})
        except GraphError as exc:
            attempts = e["attempts"] + 1
            # A clear refusal can be retried. After a timeout or 5xx the message may have arrived.
            refused = exc.status is not None and exc.status < 500
            if refused and attempts < MAX_ATTEMPTS:
                done(e["id"], "waiting", str(exc), next_try=now + min(300 * 2 ** attempts, 43200))
            else:
                done(e["id"], "failed", str(exc))
            raise
        done(e["id"], "sent", now=now)
        log.info("Checklist %s sent (%s)", checklist.id, e["kind"])
        if e["kind"] == "comment" and self.public_replies:
            try:
                self.client.post_json(f"{e['id']}/replies", {"message": random.choice(self.public_replies)})
            except GraphError as exc:
                done(e["id"], "sent", f"Публічна відповідь не вийшла: {exc}", now=now)
        return None


# ---------------------------------------------------------------- background thread
def current_token(contacts: Contacts, env_token: str, now: float) -> str:
    """Token from the environment, or its refreshed copy; refreshes it once a month."""
    source = hashlib.sha256(env_token.encode()).hexdigest()
    if contacts.get("token_source") != source:      # a new secret was deployed
        contacts.set("token", env_token)
        contacts.set("token_at", str(now))
        contacts.set("token_source", source)
    token = contacts.get("token")
    if now - float(contacts.get("token_at", "0")) > TOKEN_REFRESH_S:
        token = refresh_long_lived_token(token, host=HOST)["access_token"]
        contacts.set("token", token)
        contacts.set("token_at", str(now))
        log.info("Messaging token refreshed")
    return token


def start(root: Path, contacts: Contacts) -> Inbox | None:
    """Start polling in the background. None if IG_MESSAGING_TOKEN is not set."""
    env_token = os.environ.get("IG_MESSAGING_TOKEN", "").strip()
    if not env_token:
        log.warning("IG_MESSAGING_TOKEN is not set: comments and messages are not read")
        return None
    base_url = os.environ.get("MEDIA_BASE_URL") or "https://inst.yablonskyy.com"
    path = root / "config" / "autoreply.yml"
    config = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
    client = GraphClient(env_token, "me", host=HOST,
                         version=os.environ.get("IG_API_VERSION", "").strip() or "v26.0")
    inbox = Inbox(client, contacts, load_checklists(root, base_url), config)

    def loop() -> None:
        while True:
            try:
                try:
                    client.access_token = current_token(contacts, env_token, time.time())
                except GraphError as exc:   # the old token still works for another month
                    client.access_token = contacts.get("token") or env_token
                    log.warning("Token refresh failed: %s", exc)
                inbox.poll()
            except Exception as exc:  # keep polling whatever one odd comment does
                inbox.errors = [f"{type(exc).__name__}: {exc}"]
                log.exception("Poll failed")
            time.sleep(POLL_S)

    threading.Thread(target=loop, name="inbox", daemon=True).start()
    return inbox
