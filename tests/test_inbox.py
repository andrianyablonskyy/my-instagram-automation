import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer

import pytest

from igauto.auth import COOKIE, Auth
from igauto.contacts import Contacts
from igauto.graph import GraphError
from igauto.inbox import Inbox, current_token, load_checklists, matches
from igauto.server import make_handler, resolve_checklist

NOW = 1_800_000_000.0
KEYS = ["чекліст", "чеклист", "checklist"]


def ts(at):
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")


class FakeInstagram:
    """Answers like graph.instagram.com and keeps what was sent."""

    def __init__(self):
        self.comments, self.messages, self.sent, self.fail = [], [], [], None

    def comment(self, cid, user, text, at=NOW - 60, replies=()):
        self.comments.append({"id": cid, "text": text, "timestamp": ts(at),
                              "from": {"id": "1" + user, "username": user},
                              "replies": {"data": list(replies)}})

    def dm(self, mid, user, text, at=NOW - 60):
        self.messages.append({"id": mid, "message": text, "created_time": ts(at),
                              "from": {"id": "1" + user, "username": user}})

    def get(self, path, **params):
        if path == "me":
            return {"user_id": "99", "username": "andrian.yablonskyy"}
        if path == "me/media":
            return {"data": [{"id": "m1", "permalink": "https://instagram.com/p/1",
                              "comments_count": len(self.comments)}]}
        if path == "m1/comments":   # two per page
            start = int(params.get("after", 0))
            more = start + 2 < len(self.comments)
            return {"data": self.comments[start:start + 2],
                    "paging": {"cursors": {"after": str(start + 2)}, **({"next": "x"} if more else {})}}
        if path == "me/conversations":
            return {"data": [{"id": "t1", "updated_time": str(len(self.messages))}] if self.messages else []}
        if path == "t1":
            return {"messages": {"data": self.messages}}
        raise AssertionError(path)

    def post_json(self, path, body):
        if self.fail:
            raise self.fail
        self.sent.append((path, body))
        return {}


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "checklists").mkdir()
    (tmp_path / "checklists" / "ready.pdf").write_bytes(b"%PDF")
    (tmp_path / "checklists" / "ready.yml").write_text("source: 1")
    (tmp_path / "config" / "checklists.yml").write_text(
        "checklists:\n- {id: ready, title: T, keywords: [чекліст, чеклист, checklist], "
        "file: checklists/ready.pdf, dm_text: 'Ось: {link}'}\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def ig():
    return FakeInstagram()


@pytest.fixture
def inbox(root, ig):
    contacts = Contacts(root / "data" / "contacts.db")
    contacts.set("autoreply", "on")
    box = Inbox(ig, contacts, load_checklists(root, "https://x.test"),
                {"public_replies": ["ok"], "leads": [{"label": "АУДИТ", "keywords": ["аудит"]}]}, clock=lambda: NOW)
    return box


def statuses(inbox):
    return {e["id"]: e["status"] for c in inbox.contacts.list() for e in c["events"]}


@pytest.mark.parametrize("text,ok", [
    ("ЧЕКЛІСТ", True), ("чекліст!!! 🙏", True), ("Чек-ліст, будь ласка", True), ("чек ліст", True),
    ("хочу чеклиста", True), ("Checklist pls", True), ("чек", False), ("супер пост", False), ("", False)])
def test_keyword(text, ok):
    assert matches(text, KEYS) is ok


def test_comment_gets_direct_and_public_reply_once(inbox, ig):
    ig.comment("c1", "olena", "ЧЕКЛІСТ")
    ig.comment("c2", "petro", "круто")
    ig.comment("c3", "ivan", "чек-ліст")
    ig.comment("c4", "andrian.yablonskyy", "Пишіть ЧЕКЛІСТ")
    for _ in range(3):
        inbox.poll()
    assert inbox.errors == []
    assert ig.sent == [
        ("me/messages", {"recipient": {"comment_id": "c1"},
                         "message": {"text": "Ось: https://x.test/checklists/ready.pdf"}}),
        ("c1/replies", {"message": "ok"}),
        ("me/messages", {"recipient": {"comment_id": "c3"},
                         "message": {"text": "Ось: https://x.test/checklists/ready.pdf"}}),
        ("c3/replies", {"message": "ok"})]
    assert {c["username"] for c in inbox.contacts.list()} == {"olena", "petro", "ivan"}


def test_switched_off_records_but_sends_nothing(inbox, ig):
    inbox.contacts.set("autoreply", "off")
    ig.comment("c1", "olena", "чекліст")
    inbox.poll()
    assert ig.sent == [] and statuses(inbox) == {"c1": "waiting"}
    inbox.contacts.set("autoreply", "on")
    inbox.poll()
    assert len(ig.sent) == 2


def test_off_by_default(root):
    assert Contacts(root / "new.db").enabled is False


def test_direct_keyword_lead_and_one_contact_for_both_channels(inbox, ig):
    ig.comment("c1", "olena", "цікаво")
    ig.dm("d1", "olena", "чекліст")
    ig.dm("d2", "olena", "і АУДИТ теж")
    inbox.poll()
    assert [b["recipient"] for _, b in ig.sent] == [{"id": "1olena"}]
    (c,) = inbox.contacts.list()
    assert len(c["events"]) == 3 and {e["lead"] for e in c["events"]} == {None, "АУДИТ"}


def test_no_answer_when_too_old_repeated_or_answered_by_hand(inbox, ig):
    mine = {"id": "r", "text": "Привіт", "timestamp": ts(NOW - 10), "username": "andrian.yablonskyy"}
    ig.comment("old", "a", "чекліст", at=NOW - 7 * 86400)
    ig.comment("c1", "b", "чекліст", at=NOW - 60)
    ig.comment("c2", "b", "чекліст", at=NOW - 50)
    ig.comment("hand", "c", "чекліст", replies=[mine])
    inbox.poll()
    assert statuses(inbox) == {"old": "skipped", "c1": "sent", "c2": "skipped", "hand": "skipped"}


def test_refusal_is_retried_but_timeout_is_not(inbox, ig):
    ig.comment("c1", "olena", "чекліст")
    ig.fail = GraphError("no permission", status=403)
    inbox.poll()
    assert inbox.errors == ["no permission"] and statuses(inbox) == {"c1": "waiting"}
    ig.fail = None
    inbox.poll()
    assert ig.sent == []        # waits before the next try
    inbox.clock = lambda: NOW + 3600
    ig.fail = GraphError("network error")
    inbox.poll()
    ig.fail = None
    inbox.clock = lambda: NOW + 90000
    inbox.poll()
    assert ig.sent == [] and statuses(inbox) == {"c1": "failed"}


def test_restart_during_send_does_not_resend(inbox, ig):
    inbox.contacts.set("autoreply", "off")
    ig.comment("c1", "olena", "чекліст")
    inbox.poll()
    inbox.contacts.claim("c1")
    again = Contacts(inbox.contacts.path)
    assert again.due(NOW) == [] and again.list()[0]["events"][0]["status"] == "failed"


def test_checklist_added_later_answers_known_comment(inbox, ig):
    ready, inbox.checklists = inbox.checklists, {}
    ig.comment("c1", "olena", "чекліст")
    inbox.poll()
    assert statuses(inbox) == {"c1": None}
    inbox.checklists = ready
    inbox.poll()
    assert statuses(inbox) == {"c1": "sent"}


def test_forgotten_account_stays_deleted_until_it_writes_again(inbox, ig):
    ig.comment("c1", "olena", "привіт")
    inbox.poll()
    assert inbox.contacts.forget(inbox.contacts.list()[0]["id"], NOW)
    inbox.poll()
    assert inbox.contacts.list() == []
    assert b"olena" not in inbox.contacts.path.read_bytes()
    ig.comment("c2", "olena", "знову я", at=NOW + 60)
    inbox.poll()
    assert statuses(inbox) == {"c2": None}


def test_token_refreshes_monthly_and_new_secret_wins(root, monkeypatch):
    contacts = Contacts(root / "t.db")
    monkeypatch.setattr("igauto.inbox.refresh_long_lived_token", lambda t, host: {"access_token": t + "+"})
    assert current_token(contacts, "A", NOW) == "A"
    assert current_token(contacts, "A", NOW + 31 * 86400) == "A+"
    assert current_token(contacts, "A", NOW + 32 * 86400) == "A+"
    assert current_token(contacts, "B", NOW + 33 * 86400) == "B"


def test_only_checklist_pdfs_are_public(root):
    assert resolve_checklist(root, "/checklists/ready.pdf") is not None
    for bad in ("/checklists/ready.yml", "/checklists/../config/checklists.yml", "/checklists/",
                "/checklists/a/ready.pdf"):
        assert resolve_checklist(root, bad) is None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def test_contacts_page_needs_login_and_same_origin(inbox, ig, root):
    ig.comment("c1", "olena", "<script>alert(1)</script> {{USER}}")
    inbox.poll()
    auth = Auth("andrian", "pw", b"k")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root, "v", auth, inbox.contacts, inbox))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    cookie = {"Cookie": f"{COOKIE}={auth.issue()}"}

    def call(path, headers=None, form=None):
        data = urllib.parse.urlencode(form).encode() if form else None
        req = urllib.request.Request(base + path, data=data, headers=headers or {})
        try:
            with urllib.request.build_opener(NoRedirect).open(req) as r:
                return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, ""

    try:
        code, headers, _ = call("/contacts")
        assert code == 303 and headers["Location"] == "/login"
        code, _, html = call("/contacts", cookie)
        assert code == 200 and "@olena" in html and "<script>" not in html
        off = {"state": "off"}
        assert call("/contacts/autoreply", {"Origin": base}, off)[1]["Location"] == "/login"
        assert call("/contacts/autoreply", {**cookie, "Origin": "https://evil.test"}, off)[0] == 403
        assert inbox.contacts.enabled
        assert call("/contacts/autoreply", {**cookie, "Origin": base}, off)[0] == 303
        assert not inbox.contacts.enabled
        assert call("/privacy")[0] == 200
        assert call("/checklists/ready.pdf")[1]["Content-Type"] == "application/pdf"
    finally:
        httpd.shutdown()
