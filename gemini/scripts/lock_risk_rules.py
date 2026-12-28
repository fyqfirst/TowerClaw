#!/usr/bin/env python3
"""锁定/重新锁定硬风控规则文件（仅限人工操作）。

首次运行: python scripts/lock_risk_rules.py
人工修改规则后: python scripts/lock_risk_rules.py --relock  (需输入 I CONFIRM)
"""
from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "config" / "risk_rules.yaml"
CHECKSUM = ROOT / "config" / "risk_rules.sha256"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--relock", action="store_true")
    args = ap.parse_args()
    if not RULES.exists():
        print(f"[ERROR] 缺少 {RULES}", file=sys.stderr)
        return 1
    if CHECKSUM.exists():
        if not args.relock:
            print("校验文件已存在。若确为人工调整规则，请使用 --relock。")
            return 1
        answer = input("你正在修改硬风控规则！此操作只能由人工完成。输入 I CONFIRM 继续: ").strip()
        if answer != "I CONFIRM":
            print("已取消。")
            return 1
    digest = hashlib.sha256(RULES.read_bytes()).hexdigest()
    CHECKSUM.write_text(digest + "  config/risk_rules.yaml\n", encoding="utf-8")
    for p in (RULES, CHECKSUM):
        os.chmod(p, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    print(f"已锁定 {RULES.name} sha256={digest}")
    print("已设置只读权限 (444)。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
