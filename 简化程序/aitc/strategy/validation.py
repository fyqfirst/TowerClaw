"""Strategy validation: 4-group comparison, out-of-sample, sensitivity, cost stress."""
from __future__ import annotations

import sqlite3
from typing import Any, Dict, List

from ..contracts import INSTRUMENT_MAP
from ..marketdata import load_bars
from ..util import canonical_json, now_iso, sha256_hex
from .backtest import STRATEGY_SPECS, dual_ma_signals, run_backtest


def _ensure_strategy_version(conn: sqlite3.Connection, strategy_id: str, spec: Dict[str, Any]) -> str:
    vid = f"{strategy_id}@{spec['version']}"
    rule_hash = sha256_hex(canonical_json(spec["params"]))
    conn.execute(
        "INSERT OR IGNORE INTO strategy_versions (id, name, version, params_json, rule_hash, status) VALUES (?,?,?,?,?,?)",
        (vid, spec["name"], spec["version"], canonical_json(spec["params"]), rule_hash, "BACKTESTED"),
    )
    conn.commit()
    return vid


def evaluate_strategy(conn: sqlite3.Connection, instrument_id: str, strategy_id: str = "A_dual_ma",
                      cost_multiplier: float = 1.0) -> Dict[str, Any]:
    inst = INSTRUMENT_MAP[instrument_id]
    contract = inst["contract"]
    bars = load_bars(conn, contract["id"])
    spec = STRATEGY_SPECS[strategy_id]
    signals = spec["fn"](bars)
    return run_backtest(bars, signals, contract, cost_multiplier=cost_multiplier)


def run_comparison(conn: sqlite3.Connection, instrument_id: str | None = None, store: bool = True) -> Dict[str, Any]:
    """Run A/B/C/D comparison on one instrument (default: 沪铜) with OOS split."""
    if instrument_id is None:
        instrument_id = "CU"
    inst = INSTRUMENT_MAP[instrument_id]
    contract = inst["contract"]
    bars = load_bars(conn, contract["id"])
    if len(bars) < 80:
        raise RuntimeError("insufficient history for validation")
    split = int(len(bars) * 0.7)
    train, test = bars[:split], bars[split:]

    results: Dict[str, Any] = {}
    for sid, spec in STRATEGY_SPECS.items():
        full = run_backtest(bars, spec["fn"](bars), contract)
        oos = run_backtest(test, spec["fn"](test), contract)
        stress = run_backtest(bars, spec["fn"](bars), contract, cost_multiplier=2.0)
        results[sid] = {
            "name": spec["name"],
            "params": spec["params"],
            "full": {k: v for k, v in full.items() if k != "equity_curve"},
            "out_of_sample": {k: v for k, v in oos.items() if k != "equity_curve"},
            "cost_stress_2x": {k: v for k, v in stress.items() if k != "equity_curve"},
            "data_window": {"start": bars[0]["ts"], "end": bars[-1]["ts"], "bars": len(bars),
                             "split": test[0]["ts"]},
        }

    # Parameter sensitivity for A (fast/slow grid) on OOS window.
    sensitivity = []
    for fast in (5, 10, 15):
        for slow in (20, 30, 40):
            if fast >= slow:
                continue
            r = run_backtest(test, dual_ma_signals(test, fast, slow), contract)
            sensitivity.append({"fast": fast, "slow": slow, "oos_return": r["total_return"],
                                 "oos_sharpe": r["sharpe"], "oos_drawdown": r["max_drawdown"]})

    # Store versions and validation reports.
    version_ids = {}
    if not store:
        return {"instrument": inst["name"], "instrument_id": inst["id"], "contract": contract["id"],
                "comparison": results, "param_sensitivity": sensitivity, "comparison_id": None, "version_ids": {}}
    for sid, spec in STRATEGY_SPECS.items():
        vid = _ensure_strategy_version(conn, sid, spec)
        version_ids[sid] = vid
        conn.execute(
            "INSERT INTO validation_reports (id, strategy_version_id, kind, result_json, passed) VALUES (?,?,?,?,?)",
            (f"VAL-{sid}-{inst['id']}-{now_iso()}", vid, "comparison", canonical_json(results[sid]), 1),
        )
    comparison_id = f"BT-{inst['id']}-{now_iso()}"
    conn.execute(
        "INSERT INTO backtest_runs (id, strategy_version_id, window_start, window_end, cost_model_json, metrics_json, is_out_of_sample) VALUES (?,?,?,?,?,?,?)",
        (comparison_id, version_ids["A_dual_ma"], bars[0]["ts"], bars[-1]["ts"],
         canonical_json({"slippage_bps": 1.0, "fee": "per_lot", "stress_multiplier": 2.0}),
         canonical_json(results), 0),
    )
    conn.commit()
    return {"instrument": inst["name"], "instrument_id": inst["id"], "contract": contract["id"],
            "comparison": results, "param_sensitivity": sensitivity, "comparison_id": comparison_id,
            "version_ids": version_ids}


def forward_evidence_summary(conn: sqlite3.Connection) -> Dict[str, Any]:
    rows = conn.execute(
        "SELECT outcome, COUNT(*) AS n FROM predictions WHERE outcome IS NOT NULL GROUP BY outcome"
    ).fetchall()
    counts = {r["outcome"]: r["n"] for r in rows}
    total = sum(counts.values())
    return {"total_evaluated": total, "counts": counts,
            "note": "样本不足时标记为证据不足，不因一两次亏损判定策略失效"}


def ensure_versions(conn: sqlite3.Connection) -> Dict[str, str]:
    ids = {}
    for sid, spec in STRATEGY_SPECS.items():
        ids[sid] = _ensure_strategy_version(conn, sid, spec)
    return ids
