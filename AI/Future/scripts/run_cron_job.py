#!/usr/bin/env python3
"""Deterministic cron job runner for the futures system.

Jobs (weekdays, Asia/Shanghai):
  premarket 08:30 -> fetch_intel -> fetch_market -> screen_universe
  postclose 15:15 -> daily_review
  night     20:30 -> fetch_intel -> fetch_market -> screen_universe
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

JOBS: Dict[str, List[List[str]]] = {
    "premarket": [
        ["scripts/fetch_intel.py"],
        ["scripts/fetch_market.py"],
        ["scripts/screen_universe.py"],
    ],
    "postclose": [
        ["scripts/daily_review.py"],
    ],
    "night": [
        ["scripts/fetch_intel.py"],
        ["scripts/fetch_market.py"],
        ["scripts/screen_universe.py"],
    ],
}


def _summary_of(script: str, parsed: Dict[str, Any]) -> Dict[str, Any]:
    keys = [
        "ok", "elapsed_sec", "trading_date", "symbols_ok", "symbols_failed",
        "as_of", "funnel", "summary", "date", "review_path", "stats", "account",
    ]
    out = {k: parsed.get(k) for k in keys if k in parsed}
    out["script"] = script
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="运行 Hermes Cron 定时任务链")
    parser.add_argument("job", choices=sorted(JOBS.keys()))
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    C.ensure_dirs()
    started = C.now_iso()
    t0 = time.time()
    stamp = C.shanghai_now().strftime("%Y%m%d_%H%M%S")
    log_path = C.LOG_DIR / f"cron_{args.job}_{stamp}.log"
    steps: List[Dict[str, Any]] = []
    log_lines: List[str] = [f"# job={args.job} started={started} cwd={C.ROOT}"]

    overall_ok = True
    for cmd in JOBS[args.job]:
        script = cmd[0]
        full_cmd = [sys.executable, str(C.ROOT / script)] + cmd[1:]
        step_t0 = time.time()
        proc = subprocess.run(full_cmd, cwd=str(C.ROOT), capture_output=True, text=True)
        elapsed = round(time.time() - step_t0, 2)
        log_lines.append(f"\n===== {script} returncode={proc.returncode} elapsed={elapsed}s =====")
        if proc.stdout:
            log_lines.append("--- stdout ---\n" + proc.stdout)
        if proc.stderr:
            log_lines.append("--- stderr ---\n" + proc.stderr)
        parsed: Dict[str, Any] = {}
        parse_error = None
        try:
            parsed = json.loads(proc.stdout) if proc.stdout.strip() else {}
        except Exception as e:  # noqa: BLE001
            parse_error = f"{type(e).__name__}: {e}"
        step_ok = proc.returncode == 0 and bool(parsed.get("ok", False))
        overall_ok = overall_ok and step_ok
        steps.append(
            {
                "script": script,
                "returncode": proc.returncode,
                "elapsed_sec": elapsed,
                "ok": step_ok,
                "parse_error": parse_error,
                "summary": _summary_of(script, parsed) if parsed else None,
            }
        )

    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    out = {
        "script": "run_cron_job.py",
        "job": args.job,
        "ok": overall_ok,
        "started_at": started,
        "finished_at": C.now_iso(),
        "elapsed_sec": round(time.time() - t0, 2),
        "log_path": str(log_path),
        "steps": steps,
    }
    if args.quiet:
        out = {k: v for k, v in out.items() if k != "steps"} | {"step_count": len(steps)}
    C.print_json(out)
    if not overall_ok:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        C.emit_error("run_cron_job.py", e)
        sys.exit(1)
