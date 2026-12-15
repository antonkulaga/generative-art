"""Where the shared, git-ignored directories live.

The root holds `data/media/`, `cache/` and `outputs/`. It is taken from `--root`, else the environment variable
`GENART_ROOT`, else the repository checkout that contains this package. A git worktree must pass the main
checkout's root explicitly (or set `GENART_ROOT`), so every session shares one media and cache tree.
"""

from __future__ import annotations

import os
from pathlib import Path


def repo_root_of_package() -> Path:
    return Path(__file__).resolve().parents[3]


def resolve_root(root: str | Path | None = None) -> Path:
    if root is not None:
        return Path(root).resolve()
    env = os.environ.get("GENART_ROOT")
    if env:
        return Path(env).resolve()
    return repo_root_of_package()
