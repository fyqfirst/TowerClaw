-- AITC V3.2 数据库 DDL 草案（SQLite）
-- 原则：事实数据与 AI 结论分表；预测/审计/账本只追加；模拟与实盘隔离（env 固定 paper）。

PRAGMA foreign_keys = ON;

-- ============ 基础与合约 ============
CREATE TABLE IF NOT EXISTS instruments (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    exchange TEXT NOT NULL,
    sector TEXT,
    chain TEXT,
    is_financial INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS contracts (
    id TEXT PRIMARY KEY,
    instrument_id TEXT NOT NULL REFERENCES instruments(id),
    exchange_code TEXT NOT NULL,
    multiplier REAL NOT NULL,
    tick_size REAL NOT NULL,
    list_date TEXT,
    expire_date TEXT,
    is_main INTEGER NOT NULL DEFAULT 0,
    margin_rate TEXT,
    fee_rule TEXT,
    delivery_note TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS calendar_days (
    trade_date TEXT NOT NULL,
    exchange TEXT NOT NULL,
    session TEXT NOT NULL,          -- day / night
    trading_date TEXT NOT NULL,     -- 夜盘归属交易日
    is_holiday INTEGER NOT NULL DEFAULT 0,
    timezone TEXT NOT NULL DEFAULT 'Asia/Shanghai',
    PRIMARY KEY (trade_date, exchange, session)
);

-- ============ 行情与数据质量 ============
CREATE TABLE IF NOT EXISTS bars (
    contract_id TEXT NOT NULL REFERENCES contracts(id),
    period TEXT NOT NULL,           -- 1m/15m/1h/1d/1w
    ts TEXT NOT NULL,
    open REAL, high REAL, low REAL, close REAL,
    volume REAL, open_interest REAL,
    data_version TEXT NOT NULL,
    quality_status TEXT NOT NULL DEFAULT 'ok',  -- ok/warn/stale/missing/revised
    source TEXT NOT NULL,
    PRIMARY KEY (contract_id, period, ts, data_version)
);

CREATE TABLE IF NOT EXISTS data_quality (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset TEXT NOT NULL,
    record_key TEXT NOT NULL,
    source TEXT NOT NULL,
    source_ts TEXT,
    publish_ts TEXT,
    available_ts TEXT,
    collected_ts TEXT NOT NULL,
    status TEXT NOT NULL,           -- ok/missing/delayed/revised/anomaly
    detail TEXT,
    UNIQUE (dataset, record_key, collected_ts)
);

CREATE TABLE IF NOT EXISTS intel_items (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    source TEXT NOT NULL,
    url TEXT,
    event_ts TEXT,
    publish_ts TEXT,
    collected_ts TEXT NOT NULL,
    country TEXT,
    instrument_ids TEXT,            -- JSON array
    unit TEXT,
    raw_value TEXT,
    revised_value TEXT,
    snapshot_version TEXT NOT NULL,
    credibility REAL,
    license TEXT,
    chain_note TEXT,
    impact_note TEXT,
    content TEXT
);

-- ============ 策略与验证 ============
CREATE TABLE IF NOT EXISTS strategy_versions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    params_json TEXT NOT NULL,
    rule_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'RESEARCH',   -- RESEARCH/BACKTESTED/SHADOW/PAPER/DEGRADED/RETIRED
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS backtest_runs (
    id TEXT PRIMARY KEY,
    strategy_version_id TEXT NOT NULL REFERENCES strategy_versions(id),
    window_start TEXT NOT NULL,
    window_end TEXT NOT NULL,
    cost_model_json TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    is_out_of_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS validation_reports (
    id TEXT PRIMARY KEY,
    strategy_version_id TEXT NOT NULL REFERENCES strategy_versions(id),
    kind TEXT NOT NULL,             -- out_of_sample/rolling/param_sensitivity/cost_stress/cross_symbol/forward
    result_json TEXT NOT NULL,
    passed INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS market_regime (
    instrument_id TEXT NOT NULL,
    trade_date TEXT NOT NULL,
    regime TEXT NOT NULL,           -- trend_up/trend_down/range/high_vol/event/illiquid
    strength REAL,
    metrics_json TEXT,
    PRIMARY KEY (instrument_id, trade_date)
);

-- ============ 预测前向账本（只追加，不可覆盖） ============
CREATE TABLE IF NOT EXISTS predictions (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    instrument_id TEXT NOT NULL,
    contract_id TEXT,
    predicted_at TEXT NOT NULL,
    direction TEXT NOT NULL,        -- long/short/wait/observe/abstain
    horizon_days INTEGER,
    entry_condition TEXT,
    invalidate_condition TEXT,
    stop_loss TEXT,
    target TEXT,
    position_hint TEXT,
    data_snapshot_version TEXT NOT NULL,
    model_version TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    agent_version TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    record_hash TEXT NOT NULL,
    is_traded INTEGER NOT NULL DEFAULT 0,
    is_vetoed INTEGER NOT NULL DEFAULT 0,
    outcome TEXT,                   -- pending/hit/miss/no_trigger/vetoed/abstain
    evaluated_at TEXT,
    prev_id TEXT                    -- 修订关联，禁止覆盖
);

-- Predictions are append-only: only evaluation columns (is_traded/is_vetoed/outcome/evaluated_at) may change.
CREATE TRIGGER IF NOT EXISTS predictions_no_update
BEFORE UPDATE ON predictions
WHEN OLD.id IS NOT NEW.id
  OR OLD.instrument_id IS NOT NEW.instrument_id
  OR OLD.contract_id IS NOT NEW.contract_id
  OR OLD.predicted_at IS NOT NEW.predicted_at
  OR OLD.direction IS NOT NEW.direction
  OR OLD.horizon_days IS NOT NEW.horizon_days
  OR OLD.entry_condition IS NOT NEW.entry_condition
  OR OLD.invalidate_condition IS NOT NEW.invalidate_condition
  OR OLD.stop_loss IS NOT NEW.stop_loss
  OR OLD.target IS NOT NEW.target
  OR OLD.position_hint IS NOT NEW.position_hint
  OR OLD.data_snapshot_version IS NOT NEW.data_snapshot_version
  OR OLD.model_version IS NOT NEW.model_version
  OR OLD.prompt_version IS NOT NEW.prompt_version
  OR OLD.agent_version IS NOT NEW.agent_version
  OR OLD.evidence_json IS NOT NEW.evidence_json
  OR OLD.record_hash IS NOT NEW.record_hash
  OR OLD.prev_id IS NOT NEW.prev_id
BEGIN
    SELECT RAISE(ABORT, 'predictions core fields are append-only');
END;

CREATE TRIGGER IF NOT EXISTS predictions_no_delete
BEFORE DELETE ON predictions
BEGIN
    SELECT RAISE(ABORT, 'predictions is append-only');
END;

-- ============ 机会 / 决策 / 审计 ============
CREATE TABLE IF NOT EXISTS opportunities (
    id TEXT PRIMARY KEY,
    instrument_id TEXT NOT NULL,
    contract_id TEXT,
    scanned_at TEXT NOT NULL,
    score REAL,
    signals_json TEXT,
    status TEXT NOT NULL DEFAULT 'candidate'   -- candidate/researching/vetoed/approved/rejected
);

CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    opportunity_id TEXT REFERENCES opportunities(id),
    prediction_id TEXT REFERENCES predictions(id),
    created_at TEXT NOT NULL,
    agent_opinions_json TEXT NOT NULL,
    redteam_report_json TEXT,
    ceo_decision TEXT NOT NULL,     -- long/short/wait/no_trade
    entry_range TEXT,
    stop_condition TEXT,
    target_range TEXT,
    position_plan_json TEXT,
    evidence_json TEXT,
    confidence REAL,
    reason TEXT,
    risk_check_id TEXT,
    status TEXT NOT NULL DEFAULT 'draft'   -- draft/vetoed/approved/executed/rejected
);

CREATE TABLE IF NOT EXISTS risk_checks (
    id TEXT PRIMARY KEY,
    decision_id TEXT NOT NULL REFERENCES decisions(id),
    checked_at TEXT NOT NULL,
    passed INTEGER NOT NULL,
    rule_results_json TEXT NOT NULL,
    engine_version TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    parent_id TEXT,
    kind TEXT NOT NULL,
    agent_id TEXT,
    idempotency_key TEXT UNIQUE,
    status TEXT NOT NULL DEFAULT 'queued',   -- queued/running/succeeded/failed/retrying/cancelled
    payload_json TEXT,
    result_json TEXT,
    retries INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    started_at TEXT,
    ended_at TEXT
);

CREATE TABLE IF NOT EXISTS task_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL REFERENCES tasks(id),
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    event TEXT NOT NULL,
    detail TEXT
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id TEXT PRIMARY KEY,
    task_id TEXT REFERENCES tasks(id),
    agent_id TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    agent_version TEXT NOT NULL,
    input_digest TEXT,
    output_json TEXT,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    cost_cny REAL NOT NULL DEFAULT 0,
    duration_ms INTEGER,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT
);

CREATE TABLE IF NOT EXISTS budget_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    scope TEXT NOT NULL,            -- agent/task/model/day/month
    scope_key TEXT NOT NULL,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    cost_cny REAL NOT NULL DEFAULT 0,
    category TEXT                   -- model/data/infra/reserve
);

CREATE TABLE IF NOT EXISTS audit_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    actor TEXT NOT NULL,            -- user/ceo/agent/program
    action TEXT NOT NULL,
    target TEXT,
    detail_json TEXT,
    prev_hash TEXT,
    record_hash TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;

CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;

-- ============ 模拟交易（env 固定 paper） ============
CREATE TABLE IF NOT EXISTS paper_accounts (
    id TEXT PRIMARY KEY,
    env TEXT NOT NULL DEFAULT 'paper' CHECK (env = 'paper'),
    initial_capital REAL NOT NULL,
    equity REAL NOT NULL,
    available REAL NOT NULL,
    margin_used REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES paper_accounts(id),
    decision_id TEXT REFERENCES decisions(id),
    contract_id TEXT NOT NULL REFERENCES contracts(id),
    side TEXT NOT NULL,             -- buy/sell
    offset TEXT NOT NULL,           -- open/close/close_today/close_yesterday
    order_type TEXT NOT NULL,
    price REAL,
    qty REAL NOT NULL,
    filled_qty REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending/submitted/partial/filled/cancelling/cancelled/failed
    idempotency_key TEXT NOT NULL UNIQUE,
    reject_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fills (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    price REAL NOT NULL,
    qty REAL NOT NULL,
    fee REAL NOT NULL DEFAULT 0,
    slippage REAL NOT NULL DEFAULT 0,
    filled_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS positions (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES paper_accounts(id),
    contract_id TEXT NOT NULL REFERENCES contracts(id),
    direction TEXT NOT NULL,        -- long/short
    qty REAL NOT NULL,
    avg_price REAL NOT NULL,
    stop_loss REAL,
    take_profit REAL,
    realized_pnl REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS cash_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL REFERENCES paper_accounts(id),
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    kind TEXT NOT NULL,             -- fill/fee/pnl/adjust
    ref_id TEXT,
    amount REAL NOT NULL,
    balance REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS reconciliations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    passed INTEGER NOT NULL,
    detail_json TEXT
);

-- ============ 记忆与绩效 ============
CREATE TABLE IF NOT EXISTS knowledge_items (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,             -- market/strategy/decision/performance/agent
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    refs_json TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS strategy_health (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy_version_id TEXT NOT NULL REFERENCES strategy_versions(id),
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    status TEXT NOT NULL,           -- ok/degraded/paused
    metric_json TEXT,
    note TEXT
);

CREATE TABLE IF NOT EXISTS agent_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id TEXT NOT NULL,
    period TEXT NOT NULL,           -- YYYY-MM-DD / YYYY-Www / YYYY-MM
    quality_score REAL,
    metrics_json TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
