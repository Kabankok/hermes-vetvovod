"""Read small, project-scoped excerpts for the map's explicit sources and linked chat."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

DEFAULT_DOCUMENTS = ("AGENTS.md", "README.md")
DOCUMENT_LIMIT = 4
DOCUMENT_CHARS = 3500
MESSAGE_CHARS = 1300
MESSAGE_LIMIT = 6
TEXT_SUFFIXES = frozenset({".md", ".txt", ".rst", ".adoc", ".org", ".csv"})
OPEN_SUFFIXES = TEXT_SUFFIXES | {".pdf", ".docx", ".xlsx", ".png", ".jpg", ".jpeg", ".webp"}
PROJECT_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
SESSION_ID = re.compile(r"[A-Za-z0-9_.:-]{1,160}")
PRIVATE_COMPONENT = re.compile(
    r"(?:^|[._ -])(?:env|auth|credentials?|secrets?|tokens?|cookies?|vault|passwords?|passwd"
    r"|keychains?|private[._ -]keys?|api[._ -]keys?|id[._ -](?:rsa|ed25519)|browser[._ -]profiles?)"
    r"(?:[._ -]|$)", re.IGNORECASE,
)
DEVICE_COMPONENT = re.compile(r"^(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)", re.IGNORECASE)
UNAVAILABLE = (OSError, RuntimeError, ValueError, sqlite3.Error)


def _plain_stat(path: Path) -> os.stat_result:
    info = path.lstat()
    attributes = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("Linked or hidden path")
    return info


def _readonly_db(home: Path, name: str):
    path = home / name
    if not stat.S_ISREG(_plain_stat(path).st_mode):
        raise ValueError("Database unavailable")
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2))


def _path_key(value: str) -> str:
    return os.path.normcase(os.path.normpath(value))


def _active_registry(home: Path) -> list[tuple[str, str]]:
    try:
        with _readonly_db(home, "projects.db") as db:
            return db.execute(
                "SELECT id, primary_path FROM projects WHERE archived = 0 AND primary_path IS NOT NULL"
            ).fetchall()
    except FileNotFoundError:
        return []


def _known_workspace(home: Path, candidate: str) -> bool:
    """The sidebar also exposes workspaces already observed by this profile."""
    key = _path_key(candidate)
    try:
        with _readonly_db(home, "projects.db") as db:
            if any(_path_key(root) == key for (root,) in db.execute("SELECT root FROM discovered_repos")):
                return True
    except (FileNotFoundError, sqlite3.OperationalError):
        pass

    try:
        with _readonly_db(home, "state.db") as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(sessions)")}
            for column in ("cwd", "git_repo_root"):
                if column not in columns:
                    continue
                rows = db.execute(f"SELECT DISTINCT {column} FROM sessions WHERE hidden = 0 AND {column} IS NOT NULL")
                if any(isinstance(root, str) and _path_key(root) == key for (root,) in rows):
                    return True
    except FileNotFoundError:
        pass
    return False


def _project_root(home: Path, project_id: object, registry: list[tuple[str, str]]) -> Path:
    if not isinstance(project_id, str) or not project_id or len(project_id) > 1024:
        raise ValueError("Project ID required")
    if project_id.startswith("["):
        value = json.loads(project_id)
        if not isinstance(value, list) or len(value) != 3 or value[0] != "gateway-project" or not isinstance(value[2], str):
            raise ValueError("Unknown project ID")
        project_id = value[2]

    candidate = next((path for rid, path in registry if rid == project_id), None)
    if candidate is None:
        if PROJECT_ID.fullmatch(project_id) or not Path(project_id).is_absolute():
            raise ValueError("Unknown project ID")
        registered = next((path for _, path in registry if _path_key(path) == _path_key(project_id)), None)
        if registered is None and not _known_workspace(home, project_id):
            raise ValueError("Unknown project folder")
        candidate = registered or project_id

    root = Path(candidate)
    user_home = Path.home().resolve()
    profiles = home.parent if home.parent.name.casefold() == "profiles" else home / "profiles"
    hermes_root = profiles.parent
    if (not root.is_absolute() or candidate.startswith(("//", "\\\\")) or root.parent == root
            or root in {home, hermes_root, user_home, user_home.parent} or root.is_relative_to(profiles)
            or root.name.startswith(".") or PRIVATE_COMPONENT.search(root.name)):
        raise ValueError("Unavailable project folder")
    if root.resolve(strict=True) != root or not stat.S_ISDIR(_plain_stat(root).st_mode):
        raise ValueError("Unavailable project folder")
    return root


def _document_path(root: Path, relative: object) -> tuple[str, Path]:
    if not isinstance(relative, str) or not relative or len(relative) > 512:
        raise ValueError("Document path required")
    normalized = relative.replace("\\", "/")
    parts = normalized.split("/")
    if any(
        not part or part.startswith(".") or part.endswith((" ", "."))
        or PRIVATE_COMPONENT.search(part) or DEVICE_COMPONENT.match(part)
        or any(ord(char) < 32 or char in ':*?"<>|' for char in part)
        for part in parts
    ) or Path(parts[-1]).suffix.casefold() not in OPEN_SUFFIXES:
        raise ValueError("Unknown project document")

    path = root
    for part in parts:
        path /= part
        _plain_stat(path)
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Project document unavailable")
    return normalized, path


def _read_excerpt(path: Path) -> str:
    if path.suffix.casefold() not in TEXT_SUFFIXES:
        return ""
    try:
        with path.open(encoding="utf-8-sig") as source:
            return source.read(DOCUMENT_CHARS)
    except UnicodeError:
        return ""


def _project_documents(root: Path, paths: object) -> list[dict]:
    references = paths[:12] if isinstance(paths, list) else []
    documents = []
    seen = set()
    for reference in (*references, *DEFAULT_DOCUMENTS):
        try:
            relative, path = _document_path(root, reference)
            if path in seen:
                continue
            text = _read_excerpt(path)
        except UNAVAILABLE:
            continue
        if text:
            seen.add(path)
            documents.append({"path": relative, "text": text})
        if len(documents) == DOCUMENT_LIMIT:
            break
    return documents


def _linked_messages(home: Path, root: Path, session_id: object, registry: list[tuple[str, str]]) -> list[dict]:
    if not isinstance(session_id, str) or not SESSION_ID.fullmatch(session_id):
        return []
    try:
        with _readonly_db(home, "state.db") as db:
            row = db.execute("SELECT cwd FROM sessions WHERE id = ? AND hidden = 0", (session_id,)).fetchone()
            if not row or not row[0] or not Path(row[0]).is_absolute():
                return []
            cwd = Path(row[0]).resolve(strict=True)
            if not cwd.is_relative_to(root):
                return []
            for _, path in registry:
                registered = Path(path)
                if registered != root and registered.is_relative_to(root) and cwd.is_relative_to(registered):
                    return []
            rows = db.execute(
                """SELECT role, substr(content, 1, ?) FROM messages
                WHERE session_id = ? AND active = 1 AND role IN ('user', 'assistant')
                    AND display_kind IS NULL AND typeof(content) = 'text' AND length(trim(content)) > 0
                ORDER BY id DESC LIMIT ?""",
                (MESSAGE_CHARS, session_id, MESSAGE_LIMIT),
            ).fetchall()
    except UNAVAILABLE:
        return []
    return [{"role": role, "text": text.strip()} for role, text in reversed(rows) if text.strip()]


def read_context(home: Path, project_id: object, session_id: object = None, paths: object = None) -> dict:
    try:
        home = home.resolve(strict=True)
        registry = _active_registry(home)
        root = _project_root(home, project_id, registry)
    except UNAVAILABLE:
        return {"ok": False, "documents": [], "messages": [], "error": "Project sources unavailable"}
    return {
        "ok": True,
        "documents": _project_documents(root, paths),
        "messages": _linked_messages(home, root, session_id, registry),
    }


def open_document(home: Path, project_id: object, relative: object) -> dict:
    try:
        home = home.resolve(strict=True)
        root = _project_root(home, project_id, _active_registry(home))
        normalized, path = _document_path(root, relative)
        result = {"ok": True, "uri": path.as_uri(), "path": normalized}
        text = _read_excerpt(path)
        if text:
            result["text"] = text
    except UNAVAILABLE:
        return {"ok": False, "error": "Project document unavailable"}
    return result
