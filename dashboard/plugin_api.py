"""Profile-scoped read endpoints used by Branchwork in Hermes Desktop."""

from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from fastapi import APIRouter, Body
from hermes_constants import get_hermes_home

_path = Path(__file__).resolve().parent.parent / "project_context.py"
_spec = spec_from_file_location("hermes_branchwork_project_context", _path)
if _spec is None or _spec.loader is None:
    raise ImportError("Branchwork project context module unavailable")
_context = module_from_spec(_spec)
_spec.loader.exec_module(_context)

router = APIRouter()


@router.post("/project-context")
def project_context(body: dict = Body(...)) -> dict:
    return _context.read_context(
        get_hermes_home(), body.get("project_id"), body.get("session_id"), body.get("paths")
    )


@router.post("/project-file/open")
def open_project_file(body: dict = Body(...)) -> dict:
    return _context.open_document(get_hermes_home(), body.get("project_id"), body.get("path"))
