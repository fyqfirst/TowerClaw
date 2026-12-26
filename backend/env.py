"""Load local .env (gitignored) into os.environ without extra dependencies.

Secrets (e.g. DEEPSEEK_API_KEY) must stay in the backend environment; the
frontend never receives them. Existing environment variables win.
"""
from __future__ import annotations

import os
from pathlib import Path


def load_dotenv(path: str | None = None) -> None:
    p = Path(path) if path else Path(__file__).resolve().parents[1] / ".env"
    if not p.is_file():
        return
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v
