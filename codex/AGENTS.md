# TowerClaw V2.0 — AI Futures (Hermes entry + deterministic Python)

This repository is the V2.0 implementation of the AI futures research & trading closed-loop system.
Hermes is the single daily entry; Python services are the deterministic source of truth; the web
workbench is a visual aid; no live order placement exists anywhere.

## Iron rules (any agent / skill / script must obey)

1. **No live auto trading.** No order-placement API exists. All real orders are placed manually by
   the account holder in the futures broker software.
2. **No LLM arithmetic.** Prices, ATR, lots, margin, risk amounts, win rate, PnL, drawdown MUST come
   from `futures_ai/*.py`. The LLM only writes narrative text from provided evidence.
3. **Never modify** `config/risk_rules.yaml`, `config/risk_rules.sha256`, `futures_ai/risk.py`
   (hard risk thresholds/logic). `risk_rules.sha256` is verified on every recommendation.
4. **No mock data.** Market data comes from akshare/Sina; missing/stale data is reported as missing and
   blocks new recommendations (verdict = 观望).
5. **Accounting separation.** `manual` book = manual-declared fills (`manual_declared`); `paper` book =
   simulated performance of AI suggestions; `real` reserved for exchange-confirmed fills. Never mix.
6. **Idempotency + audit.** Repeated trade messages must not double-book; every write is hash-chained
   in `audit_log`. Ledger writes only through `futures_ai/ledger.py`.
7. **Hermes never touches the DB directly.** It calls the controlled Python services / HTTP gateway.

## Daily usage (Hermes entry)

```bash
# Start workbench + API (http://127.0.0.1:8010)
./start.sh

# One-line Hermes CLI (same gateway as the web AI assistant page)
.venv/bin/python -m futures_ai.hermes_gateway --chat "今天行情怎么样？给我下单建议。"
.venv/bin/python -m futures_ai.hermes_gateway --chat "我在 3500 价格开了 2 手 RB 多单，帮我记账。"
.venv/bin/python -m futures_ai.hermes_gateway --chat "帮我查看现在持仓情况。"
.venv/bin/python -m futures_ai.hermes_gateway --chat "查看昨天复盘"
.venv/bin/python -m futures_ai.hermes_gateway --chat "系统健康状态"
```

## Key modules (`futures_ai/`)

| module | role |
|---|---|
| `hermes_gateway.py` | unified entry: intent parse + dispatch + response formatting; exposes `get_market_overview`, `generate_trade_recommendations`, `record_manual_trade`, `run_daily_review`, `build_next_day_context` |
| `market_query.py` | `get_market_overview()`, latest quotes, freshness/staleness, session |
| `market_data.py` | real bar ingestion (akshare/Sina) into `data/trading.db` |
| `intel.py` | overseas linked futures + commodity news + macro events |
| `screener.py` | liquidity/delivery filter + indicator score -> Top 5–8 |
| `signal_manager.py` | unique Signal IDs (`SIG-YYYYMMDD-ROOT`) and lifecycle |
| `risk.py` | hard risk gate (cannot be bypassed by AI) |
| `trade_advisor.py` | `generate_trade_recommendations()`: scan -> counter-check -> risk -> cards |
| `trade_parser.py` | deterministic Chinese NL parser for manual trade declarations |
| `ledger.py` | `record_manual_trade()`: idempotent, audited, add/reduce/close/stop |
| `daily_review.py` | `run_daily_review()`: MD+JSON to `data/reviews/YYYY/MM/` |
| `daily_context.py` | `build_next_day_context()`: reads previous review + ledger + positions |
| `scheduler.py` | premarket / postclose / night jobs, persisted run log, crash recovery |
| `health_check.py` | data / DB / LLM / risk integrity / audit / jobs |
| `api.py` | FastAPI workbench + Hermes chat HTTP API |
| `llm.py` | OpenAI-compatible Qwen gateway client (narrative only, deterministic fallback) |

## Workbench pages (10)

`01 AI交易助手` (home, Hermes chat) · `02 全球市场` · `03 全市场扫描` · `04 策略研究` ·
`05 交易决策` · `06 风险中心` · `07 投资组合` · `08 交易账本` · `09 每日复盘` · `10 系统监控`

## Data layout (`data/`)

```
data/
├── trading.db                # bars, contracts, signals, trade_events, positions, equity_events, reviews, jobs, audit_log, chat_messages
├── snapshots/                # intel_latest.json, screen_latest.json, advice_latest.json
├── reviews/YYYY/MM/YYYY-MM-DD.md + .json
├── context/YYYY-MM-DD.json
└── logs/
```

## Automated jobs (launchd, weekdays Asia/Shanghai)

08:30 premarket (intel + market + screen) · 15:15 postclose (daily review + next-day context) ·
20:30 night (intel + market + screen). Install: `./scripts/install_launchd.sh`.
Config mirror: `config/hermes_cron.yaml`.

## Tests

```bash
.venv/bin/python -m pytest -q
```

Covers A01–A06 / B01–B04 / C01–C05 and exceptions (stale data, risk fail, duplicate booking,
missing fields, restart recovery, idempotent review rewrite, audit chain).

## Safety notes

- `config/risk_rules.sha256` pins the risk thresholds; any manual edit requires regenerating the
  checksum intentionally.
- `GET /api/system` shows health, data sources, jobs, audit chain and LLM status.
- Every recommendation card contains a unique Signal ID and all numbers are deterministic JSON values.

## Terminal notes (non-interactive app runs)

- The desktop app runs opencode in `run` (non-interactive) mode: any permission `ask` is auto-rejected
  and shows up as `The user rejected permission to use this specific tool call.`
- Commands referencing `/tmp/...` trigger an `external_directory` ask and are rejected. Only the working
  directory and `$TMPDIR/opencode/` are pre-approved. Put scratch files under `./.tmp/` (gitignored).
- Do not copy the lock path from `scripts/autopush.sh`: it now lives at `.git/towerclaw-autopush.lock`.
  If you need a mutex in a command, use `./.tmp/autopush.lock` (or retry on `.git/index.lock`), never `/tmp`.
- Do not start Chrome with `&` / `kill` one-liners in bash; if a browser check is needed, write a
  self-contained script under `$TMPDIR/opencode/` and run it with `node` (add `--no-sandbox` on macOS).
- A session that reaches the model input limit (~983,616 tokens) fails with
  `Range of input length should be [1, 983616]`; start a new session instead of continuing it.
