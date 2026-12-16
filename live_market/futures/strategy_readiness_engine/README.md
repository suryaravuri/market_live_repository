# Strategy Readiness Engine V1
Additive diagnostic package. Requires existing Strategy Equivalence V1/V1.1, Unified Indicator V1/V1.1, historical and calendar engines, database framework and production strategy modules. No orders, API calls or database writes. All certification flags remain false.

Run from C:\TradingEdge with .venv activated:

```powershell
python -m unittest live_market.futures.strategy_readiness_engine.test_engine -v
python -u -m live_market.futures.strategy_readiness_engine.pipeline --symbols ES.c.0 MNG.c.0 --step 100 --aggregation-step 1000 --workers 2 --dataset-id trading-edge-dec04-frozen --run-dir logs/validation/readiness-pilot --gzip --resume
python -u -m live_market.futures.strategy_readiness_engine.pipeline --all --step 100 --aggregation-step 1000 --workers 2 --dataset-id trading-edge-dec04-frozen --run-dir logs/validation/readiness-full --gzip --resume
```
Use full only after pilot review. Dataset ID is an assertion, not a DB hash. Keep DB frozen; separate read-only snapshots per worker. Resume with identical settings/source and same folder; worker count may change. Stale RUNNING.lock may be removed only after verifying all workers stopped. No reuse of equivalence checkpoints. Optional psutil for monitoring.

Sampling: every step-th segment row if eligible, plus known targets; unlike equivalence V1.1 does not force additional proxy differences. Counts are policy-specific, not unique opportunities. Frame counters count sampled observations; completed counts count full segment buckets, including warmup. Ready means evaluator coverage=100, not all indicators present. Missing field counts are conditional on frame present. Reasons and failed checks overlap only across separate metrics. Qualified means confirmed signal, coverage 100, finite ordered entry/stop/targets and positive risk; not authorization or independent risk validation. Actual actionable flag is preserved (original evaluator never sets true). Full object differences and field differences are exact, not tolerance-based. Production aggregation check uses actual completed() on same segment prefix at first sample and every aggregation-step sampled observations plus targets; 0 disables. Compares latest OHLCV, identity, timestamp and indicators with absolute 1e-8 numeric tolerance. Not full unsegmented production equivalence; production accepts some incomplete buckets. Prefix tests are synthetic only. No exhaustive readiness claim.

Outputs: manifest, per-alias JSON and anomaly JSONL(.gz), summary JSON/CSV. DIAGNOSTIC_COMPLETE indicates aggregate eligibility reconciliation, not equivalence pass. invocation_elapsed measures current invocation only; completed_worker_seconds and completed_cpu_seconds persist across resume and are sums, not wall time. Original end-to-end wall clock not reconstructed. Archive run folder after completion. Anomaly filtering inherited; use default all. No database integration tested in development.
