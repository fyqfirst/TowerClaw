"""Maintenance: consistent SQLite backups, retention and DB info.

Usage:
    python -m futures_ai.maintenance backup
    python -m futures_ai.maintenance info
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C


def backup_dir() -> Path:
    return C.data_dir() / "backups"


def backup_db(db_path: Optional[str] = None, keep: int = 10) -> Dict[str, Any]:
    src = Path(db_path or C.db_path())
    if not src.exists():
        return {"ok": False, "error": "数据库不存在: %s" % src}
    out_dir = backup_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = C.now().strftime("%Y%m%d_%H%M%S")
    dst = out_dir / ("trading_%s.db" % stamp)
    n = 1
    while dst.exists():
        n += 1
        dst = out_dir / ("trading_%s_%d.db" % (stamp, n))
    src_conn = sqlite3.connect(str(src), timeout=20.0)
    try:
        dst_conn = sqlite3.connect(str(dst))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()
    backups = sorted(out_dir.glob("trading_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    pruned = 0
    for old in backups[keep:]:
        try:
            old.unlink()
            pruned += 1
        except OSError:
            pass
    return {
        "ok": True, "path": str(dst), "size_bytes": dst.stat().st_size,
        "kept": min(len(backups), keep), "pruned": pruned, "generated_at": C.now_iso(),
    }


def db_info(db_path: Optional[str] = None) -> Dict[str, Any]:
    src = Path(db_path or C.db_path())
    info: Dict[str, Any] = {"db_path": str(src), "exists": src.exists()}
    if src.exists():
        info["size_bytes"] = src.stat().st_size
        conn = sqlite3.connect(str(src), timeout=20.0)
        try:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()]
            counts = {}
            for t in tables:
                try:
                    counts[t] = conn.execute("SELECT COUNT(*) FROM \"%s\"" % t).fetchone()[0]
                except Exception:
                    counts[t] = None
            info["tables"] = counts
        finally:
            conn.close()
    bdir = backup_dir()
    info["backups"] = sorted([p.name for p in bdir.glob("trading_*.db")]) if bdir.exists() else []
    info["data_dir"] = str(C.data_dir())
    return info


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="TowerClaw maintenance")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("backup")
    sub.add_parser("info")
    args = parser.parse_args(argv)
    if args.command == "backup":
        res = backup_db()
        print(json.dumps(U.to_jsonable(res), ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1
    if args.command == "info":
        print(json.dumps(U.to_jsonable(db_info()), ensure_ascii=False, indent=2))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
