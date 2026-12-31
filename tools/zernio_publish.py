#!/usr/bin/env python3
"""Thin wrapper delegating to skills/science-outreach/scripts/zernio_publish.py."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_CANONICAL = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "science-outreach"
    / "scripts"
    / "zernio_publish.py"
)
_spec = importlib.util.spec_from_file_location("_zernio_publish_canonical", _CANONICAL)
assert _spec is not None and _spec.loader is not None
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

# Re-export public symbols so `from tools import zernio_publish` / `import zernio_publish` works cleanly
for _name in dir(_mod):
    if not _name.startswith("_"):
        globals()[_name] = getattr(_mod, _name)


if __name__ == "__main__":
    raise SystemExit(_mod.main())
