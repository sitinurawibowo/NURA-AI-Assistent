"""Memori NURA: riwayat percakapan, catatan, tugas, dan pengingat.

Disimpan sebagai JSON sederhana agar mudah dibaca/diedit manusia.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any


class Memory:
    def __init__(self, path: str | Path, history_limit: int = 200):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.history_limit = history_limit
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {
            "messages": [],
            "notes": [],
            "todos": [],
            "reminders": [],
            "counters": {"notes": 0, "todos": 0, "reminders": 0},
            "profile": {},
        }
        self._load()

    # ------------------------------------------------------------------
    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._data.update(data)
        except (OSError, json.JSONDecodeError):
            # file korup -> backup lalu mulai baru
            try:
                self.path.replace(self.path.with_suffix(".corrupt.json"))
            except OSError:
                pass

    def save(self) -> None:
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)

    # -- pesan --------------------------------------------------------
    def add_message(self, role: str, content: str) -> None:
        with self._lock:
            self._data["messages"].append(
                {"role": role, "content": content, "ts": datetime.now().isoformat(timespec="seconds")}
            )
            if len(self._data["messages"]) > self.history_limit:
                self._data["messages"] = self._data["messages"][-self.history_limit :]
            self.save()

    def history(self, limit: int = 16) -> list[dict[str, str]]:
        with self._lock:
            msgs = self._data["messages"][-limit:]
            return [{"role": m["role"], "content": m["content"]} for m in msgs]

    def clear_history(self) -> int:
        with self._lock:
            n = len(self._data["messages"])
            self._data["messages"] = []
            self.save()
            return n

    # -- catatan ------------------------------------------------------
    def _next_id(self, kind: str) -> int:
        self._data["counters"][kind] = int(self._data["counters"].get(kind, 0)) + 1
        return self._data["counters"][kind]

    def add_note(self, text: str, tags: list[str] | None = None) -> dict[str, Any]:
        with self._lock:
            note = {
                "id": self._next_id("notes"),
                "text": text.strip(),
                "tags": tags or [],
                "created": datetime.now().isoformat(timespec="seconds"),
            }
            self._data["notes"].append(note)
            self.save()
            return note

    def notes(self, query: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._data["notes"])
        if query:
            q = query.lower()
            items = [n for n in items if q in n["text"].lower() or q in " ".join(n["tags"]).lower()]
        return items[-limit:]

    def delete_note(self, note_id: int) -> bool:
        with self._lock:
            before = len(self._data["notes"])
            self._data["notes"] = [n for n in self._data["notes"] if n["id"] != note_id]
            changed = len(self._data["notes"]) != before
            if changed:
                self.save()
            return changed

    # -- tugas --------------------------------------------------------
    def add_todo(self, text: str) -> dict[str, Any]:
        with self._lock:
            todo = {
                "id": self._next_id("todos"),
                "text": text.strip(),
                "done": False,
                "created": datetime.now().isoformat(timespec="seconds"),
            }
            self._data["todos"].append(todo)
            self.save()
            return todo

    def todos(self, only_open: bool = True) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._data["todos"])
        return [t for t in items if not only_open or not t["done"]]

    def complete_todo(self, todo_id: int) -> bool:
        with self._lock:
            for t in self._data["todos"]:
                if t["id"] == todo_id:
                    t["done"] = True
                    self.save()
                    return True
            return False

    def clear_todos(self, only_done: bool = True) -> int:
        with self._lock:
            before = len(self._data["todos"])
            self._data["todos"] = [t for t in self._data["todos"] if only_done and not t["done"]]
            self.save()
            return before - len(self._data["todos"])

    # -- pengingat ----------------------------------------------------
    def add_reminder(self, text: str, due: float) -> dict[str, Any]:
        with self._lock:
            r = {
                "id": self._next_id("reminders"),
                "text": text.strip(),
                "due": due,
                "created": datetime.now().isoformat(timespec="seconds"),
                "done": False,
            }
            self._data["reminders"].append(r)
            self.save()
            return r

    def reminders(self, include_done: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._data["reminders"])
        return items if include_done else [r for r in items if not r["done"]]

    def pop_due(self, now: float | None = None) -> list[dict[str, Any]]:
        now = time.time() if now is None else now
        with self._lock:
            due = [r for r in self._data["reminders"] if not r["done"] and r["due"] <= now]
            for r in due:
                r["done"] = True
            if due:
                self.save()
            return due

    def cancel_reminder(self, reminder_id: int) -> bool:
        with self._lock:
            for r in self._data["reminders"]:
                if r["id"] == reminder_id and not r["done"]:
                    r["done"] = True
                    self.save()
                    return True
            return False

    # -- profil -------------------------------------------------------
    def remember(self, key: str, value: str) -> None:
        with self._lock:
            self._data["profile"][key] = value
            self.save()

    def recall(self, key: str | None = None):
        with self._lock:
            if key is None:
                return dict(self._data["profile"])
            return self._data["profile"].get(key)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "messages": len(self._data["messages"]),
                "notes": len(self._data["notes"]),
                "todos": len([t for t in self._data["todos"] if not t["done"]]),
                "reminders": len([r for r in self._data["reminders"] if not r["done"]]),
            }
