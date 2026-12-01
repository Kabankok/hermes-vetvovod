from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from project_context import DOCUMENT_CHARS, DOCUMENT_LIMIT, MESSAGE_CHARS, MESSAGE_LIMIT, open_document, read_context


class ProjectContextTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        self.home = base / "profiles" / "test"
        self.home.mkdir(parents=True)
        self.project = base / "project"
        self.project.mkdir()
        self.other = base / "unrelated"
        self.other.mkdir()

        with closing(sqlite3.connect(self.home / "projects.db")) as db, db:
            db.executescript("""
                CREATE TABLE projects (id TEXT, primary_path TEXT, archived INTEGER);
                CREATE TABLE discovered_repos (root TEXT);
            """)
            db.executemany("INSERT INTO projects VALUES (?, ?, ?)", [
                ("p_map", str(self.project), 0), ("p_archived", str(self.other), 1)
            ])

        with closing(sqlite3.connect(self.home / "state.db")) as db, db:
            db.executescript("""
                CREATE TABLE sessions (id TEXT, cwd TEXT, hidden INTEGER, git_repo_root TEXT);
                CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT,
                                       content TEXT, active INTEGER, display_kind TEXT);
            """)
            db.executemany("INSERT INTO sessions VALUES (?, ?, ?, NULL)", [
                ("chat-good", str(self.project), 0), ("chat-hidden", str(self.project), 1),
                ("chat-other", str(self.other), 0),
            ])

    def write(self, relative, text):
        path = self.project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def messages(self, rows):
        with closing(sqlite3.connect(self.home / "state.db")) as db, db:
            db.executemany("INSERT INTO messages VALUES (NULL, ?, ?, ?, ?, ?)", rows)

    def test_explicit_and_default_excerpts_are_bounded_and_missing_defaults_are_optional(self):
        self.write("README.md", "Overview")
        self.write("notes/карта.md", "ю" * (DOCUMENT_CHARS + 12))
        result = read_context(self.home, "p_map", paths=["notes\\карта.md", "notes/карта.md", "missing.md"])
        self.assertTrue(result["ok"])
        self.assertEqual([doc["path"] for doc in result["documents"]], ["notes/карта.md", "README.md"])
        self.assertEqual(len(result["documents"][0]["text"]), DOCUMENT_CHARS)
        self.assertEqual(result["messages"], [])
        paths = [f"example-{i}.md" for i in range(DOCUMENT_LIMIT + 2)]
        for path in paths:
            self.write(path, "Example")
        self.assertEqual(len(read_context(self.home, "p_map", paths=paths)["documents"]), DOCUMENT_LIMIT)

    def test_rejects_unknown_archived_ids_credentials_and_traversal(self):
        self.write("notes/credentials.txt", "blocked fixture")
        self.write(".hidden.md", "blocked fixture")
        self.write("valid.md", "Example")
        for name in ("p_archived", "p_fake", "__no_project__", str(self.project.parent)):
            self.assertFalse(read_context(self.home, name)["ok"], name)
        for name in ("notes/credentials.txt", ".hidden.md", "../unrelated/notes.md", "/etc/passwd",
                     "https://example.com/a.md", "notes/CON.md", "valid.md:stream", str(self.project / "valid.md")):
            self.assertFalse(open_document(self.home, "p_map", name)["ok"], name)
        self.assertEqual(read_context(self.home, "p_map", paths=["notes/credentials.txt", "valid.md"])["documents"],
                         [{"path": "valid.md", "text": "Example"}])

    def test_linked_context_is_recent_and_requires_visible_session_in_project(self):
        self.messages([
            *[("chat-good", "user", f"note {i}", 1, None) for i in range(10)],
            ("chat-good", "assistant", "y" * (MESSAGE_CHARS + 50), 1, None),
            ("chat-good", "assistant", "hidden api wrapper", 1, "hidden"),
            ("chat-good", "assistant", "stale branch", 0, None),
            ("chat-good", "tool", "tool result", 1, None),
            ("chat-hidden", "user", "hidden chat", 1, None),
            ("chat-other", "user", "foreign project", 1, None),
        ])
        visible = read_context(self.home, "p_map", "chat-good")["messages"]
        self.assertEqual(len(visible), MESSAGE_LIMIT)
        self.assertEqual(visible[0], {"role": "user", "text": "note 5"})
        self.assertEqual(visible[-1], {"role": "assistant", "text": "y" * MESSAGE_CHARS})
        for identifier in ("chat-other", "chat-hidden", "not-real", ["chat-good"]):
            self.assertEqual(read_context(self.home, "p_map", identifier)["messages"], [])

    def test_open_document_provides_own_preview_and_refuses_links_outside(self):
        original = self.write("reference notes/Тест.md", "Readable document")
        result = open_document(self.home, "p_map", "reference notes\\Тест.md")
        self.assertEqual(result, {"ok": True, "uri": original.as_uri(), "path": "reference notes/Тест.md", "text": "Readable document"})
        outside = self.other / "outside.md"
        outside.write_text("Foreign fixture", encoding="utf-8")
        try:
            (self.project / "alias.md").symlink_to(outside)
        except OSError:
            self.skipTest("This OS account cannot create symbolic links")
        self.assertFalse(open_document(self.home, "p_map", "alias.md")["ok"])

    def test_workspaces_observed_in_profile_may_use_a_synthetic_sidebar_id(self):
        with closing(sqlite3.connect(self.home / "projects.db")) as db, db:
            db.execute("DELETE FROM projects WHERE id = 'p_map'")
        identifier = json.dumps(["gateway-project", "current", str(self.project)])
        self.assertTrue(read_context(self.home, identifier)["ok"])
        fresh_profile = self.home.parent / "different"
        fresh_profile.mkdir()
        self.assertFalse(read_context(fresh_profile, identifier)["ok"])

    def test_parent_project_does_not_read_child_projects_linked_chat(self):
        nested = self.project / "nested"
        nested.mkdir()
        with closing(sqlite3.connect(self.home / "projects.db")) as db, db:
            db.execute("INSERT INTO projects VALUES ('nested', ?, 0)", (str(nested),))
        with closing(sqlite3.connect(self.home / "state.db")) as db, db:
            db.execute("INSERT INTO sessions VALUES ('nested-chat', ?, 0, NULL)", (str(nested),))
        self.messages([("nested-chat", "user", "This belongs to the child project", 1, None)])
        self.assertEqual(read_context(self.home, "p_map", "nested-chat")["messages"], [])
        self.assertEqual(len(read_context(self.home, "nested", "nested-chat")["messages"]), 1)


if __name__ == "__main__":
    unittest.main()
