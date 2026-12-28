#!/usr/bin/env python3
"""流水线总控：供 launchd / Hermes 调用。

用法:
  python scripts/run_pipeline.py morning [--source auto]
  python scripts/run_pipeline.py night   [--source auto]
  python scripts/run_pipeline.py review  [--source auto]
  python scripts/run_pipeline.py dryrun  [--source demo]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from common import is_trading_day, log, today_cn  # noqa: E402


def run_step(name: str, args: list[str]) -> bool:
    cmd = [sys.executable, str(SCRIPTS / name), *args]
    log(f"执行 {name} {' '.join(args)}")
    started = time.time()
    proc = subprocess.run(cmd, cwd=str(ROOT))
    ok = proc.returncode == 0
    log(f"{name} 完成 rc={proc.returncode} 用时={time.time() - started:.1f}s", "INFO" if ok else "ERROR")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["morning", "night", "review", "dryrun"])
    ap.add_argument("--source", default="auto", choices=["auto", "tqsdk", "akshare", "demo"])
    ap.add_argument("--force", action="store_true", help="非交易日也执行")
    args = ap.parse_args()

    force = args.force or args.mode == "dryrun"
    if not force:
        ok, reason = is_trading_day(today_cn())
        if not ok:
            log(f"今日 {today_cn()} 非交易日（{reason}），跳过 {args.mode}")
            print(f"[SKIP] 今日 {today_cn()} 非交易日（{reason}），跳过定时任务。")
            return 0

    source = args.source
    if args.mode == "dryrun" and source == "auto":
        source = "demo"

    if args.mode in ("morning", "night", "dryrun"):
        slot = "morning" if args.mode in ("morning", "dryrun") else "night"
        session = "day" if args.mode in ("morning", "dryrun") else "night"
        steps = [
            ("fetch_market.py", ["--slot", slot, "--source", source]),
            ("screen_universe.py", ["--slot", slot, "--session", session]),
            ("fetch_intel.py", ["--slot", slot]),
            ("risk_check.py", ["--slot", slot]),
            ("render_cards.py", ["--slot", slot, "--session", session]),
        ]
        for name, sargs in steps:
            if not run_step(name, sargs):
                log(f"流水线中断于 {name}", "ERROR")
                print(f"[ERROR] 流水线中断于 {name}", file=sys.stderr)
                return 1
        if args.mode == "dryrun":
            if not run_step("daily_review.py", []):
                log("dryrun 复盘步骤失败", "ERROR")
                return 1
        cards = ROOT / "data" / "snapshots" / "latest_cards.md"
        print(f"\n流水线完成 slot={slot} session={session} 来源={source}")
        print(f"建议卡片: {cards}")
        return 0

    if args.mode == "review":
        run_step("fetch_market.py", ["--slot", "review", "--source", source])
        if not run_step("daily_review.py", []):
            return 1
        print(f"复盘完成: {ROOT / 'data' / 'reviews' / (today_cn().isoformat() + '.md')}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
