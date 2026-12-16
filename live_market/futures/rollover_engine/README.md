# Contract Rollover Engine V1
Extract into C:\TradingEdge. Requires installed database framework, historical engine V1 and metadata validator V2. No new dependencies or API calls. Stop collectors for reproducible snapshot. Run from project root:

    python -m unittest live_market.futures.rollover_engine.tests.test_rollover -v
    python -u -m live_market.futures.rollover_engine.pipeline --symbols ES.c.0
    python -u -m live_market.futures.rollover_engine.pipeline --all --warmup 200

Fixed audited range Dec 1 2025 to Dec 5 2026 exclusive UTC. Baseline JSON is the supplied historical engine report. Match requires per-alias candle counts, definition candidate counts, segment counts and exact ordered destination identities/times. Expected ES 357802 bars, 5 segments, 4 transitions; all 5465227 bars, 116 segments, 100 transitions. Reports in logs/validation/rollover-*.json and CSV. Nonzero exit on mismatch/error. Read-only repeatable read. No schema changes.

Gap = first new open minus last old close; includes elapsed market movement and is not an executable spread. Forward additive offset is research-only, not a back-adjusted series or execution price. Position manager is a safety state machine; audit probes hypothetical old positions and never fills them. Warmup counts consecutive valid observed bars, resets on identity change or degraded/blocked definition; does not compute EMA/RSI/MACD or prove calendar continuity. Research eligibility is not trading eligibility. No actual execution, exchange calendar, verified specifications, full provider completeness, or integration with existing strategy runners. Financial backtesting remains blocked. The report baseline does not independently establish initial identities or provider correctness.
