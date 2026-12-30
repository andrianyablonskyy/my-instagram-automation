"""Record of the Instagram accounts that commented or wrote to Direct (SQLite).

The file lives in the server's data volume, never in the repository: it holds other
people's data. Deleting an account removes everything about it and leaves only a hash, so
that the next poll does not bring its old comments back.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

MAX_TEXT = 300

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
  id INTEGER PRIMARY KEY, ig_id TEXT UNIQUE, username TEXT,
  first_seen REAL NOT NULL, last_seen REAL NOT NULL);
CREATE INDEX IF NOT EXISTS contacts_username ON contacts(username);
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY,
  contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,            -- comment | dm
  text TEXT NOT NULL, permalink TEXT, at REAL NOT NULL,
  checklist TEXT, lead TEXT,
  status TEXT,                   -- waiting | sending | sent | failed | skipped (NULL: no checklist asked)
  detail TEXT, attempts INTEGER NOT NULL DEFAULT 0, next_try REAL NOT NULL DEFAULT 0, sent_at REAL);
CREATE INDEX IF NOT EXISTS events_contact ON events(contact_id);
CREATE TABLE IF NOT EXISTS forgotten (key TEXT PRIMARY KEY, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def _hash(value: str) -> str:
    return hashlib.sha256(value.lower().encode()).hexdigest()


class Contacts:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
        with self._db() as db:
            db.executescript(SCHEMA)
            # A restart in the middle of a send: we can't know if it arrived, so never resend.
            db.execute("UPDATE events SET status='failed', detail='Сервер перезапустився під час надсилання' "
                       "WHERE status='sending'")

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            db = sqlite3.connect(self.path, timeout=10)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            try:
                with db:
                    yield db
            finally:
                db.close()

    # ------------------------------------------------------------ settings
    def get(self, key: str, default: str = "") -> str:
        with self._db() as db:
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set(self, key: str, value: str) -> None:
        with self._db() as db:
            db.execute("INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (key, value))

    @property
    def enabled(self) -> bool:
        return self.get("autoreply") == "on"

    # ------------------------------------------------------------ recording
    def record(self, *, event_id: str, kind: str, ig_id: str | None, username: str | None, text: str,
               at: float, permalink: str | None = None, checklist: str | None = None,
               lead: str | None = None, answered: bool = False) -> bool:
        """Store one incoming comment or message. False if known already or deleted on request."""
        if not ig_id and not username:
            return False
        with self._db() as db:
            if db.execute("SELECT 1 FROM events WHERE id=?", (event_id,)).fetchone():
                # Seen before: its checklist may have been added since, or Andrian answered by hand.
                if checklist and not answered:
                    db.execute("UPDATE events SET checklist=?, status='waiting' WHERE id=? AND status IS NULL",
                               (checklist, event_id))
                elif answered:
                    db.execute("UPDATE events SET status='skipped', detail='Ви вже відповіли самі' "
                               "WHERE id=? AND status='waiting'", (event_id,))
                return False
            keys = [_hash(v) for v in (ig_id, username) if v]
            for key in keys:
                gone = db.execute("SELECT at FROM forgotten WHERE key=?", (key,)).fetchone()
                if gone and at <= gone["at"]:
                    return False
            row = db.execute("SELECT id FROM contacts WHERE ig_id=?", (ig_id,)).fetchone() if ig_id else None
            if row is None and username:
                # Same name, and not known to be a different account that reuses it.
                row = db.execute("SELECT id FROM contacts WHERE username=? COLLATE NOCASE "
                                 "AND (ig_id IS NULL OR ? IS NULL) ORDER BY last_seen DESC",
                                 (username, ig_id)).fetchone()
            if row is None:
                cid = db.execute("INSERT INTO contacts (ig_id, username, first_seen, last_seen) VALUES (?,?,?,?)",
                                 (ig_id, username, at, at)).lastrowid
            else:
                cid = row["id"]
                db.execute("UPDATE contacts SET ig_id=COALESCE(ig_id,?), "
                           "username=CASE WHEN ?>=last_seen THEN COALESCE(?,username) ELSE username END, "
                           "first_seen=MIN(first_seen,?), last_seen=MAX(last_seen,?) WHERE id=?",
                           (ig_id, at, username, at, at, cid))
            status = ("skipped" if answered else "waiting") if checklist else None
            db.execute("INSERT INTO events (id,contact_id,kind,text,permalink,at,checklist,lead,status,detail) "
                       "VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (event_id, cid, kind, text[:MAX_TEXT], permalink, at, checklist, lead, status,
                        "Ви вже відповіли самі" if checklist and answered else None))
        return True

    # ------------------------------------------------------------ replies
    def due(self, now: float, limit: int = 20) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = db.execute(
                "SELECT e.*, c.ig_id, c.username FROM events e JOIN contacts c ON c.id=e.contact_id "
                "WHERE e.status='waiting' AND e.next_try<=? ORDER BY e.at LIMIT ?", (now, limit)).fetchall()
        return [dict(r) for r in rows]

    def sent_recently(self, contact_id: int, checklist: str, since: float) -> bool:
        with self._db() as db:
            return db.execute("SELECT 1 FROM events WHERE contact_id=? AND checklist=? AND status='sent' "
                              "AND sent_at>=?", (contact_id, checklist, since)).fetchone() is not None

    def claim(self, event_id: str) -> bool:
        """Mark as being sent, before the request, so that one event is never answered twice."""
        with self._db() as db:
            return db.execute("UPDATE events SET status='sending', attempts=attempts+1 "
                              "WHERE id=? AND status='waiting'", (event_id,)).rowcount == 1

    def finish(self, event_id: str, status: str, detail: str | None = None, *, now: float = 0,
               next_try: float = 0) -> None:
        with self._db() as db:
            db.execute("UPDATE events SET status=?, detail=?, next_try=?, sent_at=? WHERE id=?",
                       (status, detail, next_try, now if status == "sent" else None, event_id))

    # ------------------------------------------------------------ dashboard
    def list(self, limit: int = 1000) -> list[dict[str, Any]]:
        with self._db() as db:
            contacts = [dict(r) for r in db.execute(
                "SELECT * FROM contacts ORDER BY last_seen DESC LIMIT ?", (limit,))]
            for c in contacts:
                c["events"] = [dict(r) for r in db.execute(
                    "SELECT * FROM events WHERE contact_id=? ORDER BY at DESC", (c["id"],))]
        return contacts

    def forget(self, contact_id: int, now: float) -> bool:
        with self._db() as db:
            row = db.execute("SELECT ig_id, username FROM contacts WHERE id=?", (contact_id,)).fetchone()
            if not row:
                return False
            for value in (row["ig_id"], row["username"]):
                if value:
                    db.execute("INSERT INTO forgotten VALUES (?,?) ON CONFLICT(key) DO UPDATE SET at=excluded.at",
                               (_hash(value), now))
            db.execute("DELETE FROM contacts WHERE id=?", (contact_id,))
        return True
