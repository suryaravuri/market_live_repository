# Strategy Equivalence V1.1 — diagnostic only
Extract into project root. Requires installed Strategy Equivalence V1, Unified Indicator V1.1, and their existing dependencies. Optional psutil enables worker RSS and system CPU reporting. No API calls or database writes. Financial backtesting and production migration remain blocked.

## Windows PowerShell
Do not run alongside the existing long V1 job. Wait for it to finish. Activate the existing venv.

```powershell
python -m unittest live_market.futures.strategy_equivalence_engine_v1_1.test_engine -v
python -u -m live_market.futures.strategy_equivalence_engine_v1_1.pipeline --symbols ES.c.0 MNG.c.0 --step 100 --workers 2 --dataset-id trading-edge-dec04-frozen --run-dir logs/validation/strategy-v11-pilot --gzip --resume
python -m live_market.futures.strategy_equivalence_engine_v1_1.compare logs/validation/strategy-equivalence-20261214T033947673802Z.json logs/validation/strategy-v11-pilot/summary.json
```
Use dataset-id above only if the historical dataset is unchanged. The identifier is a user assertion, not a database content hash. Keep database immutable throughout all runs/resumes. Separate workers have separate read-only repeatable-read snapshots. No cross-worker snapshot guarantee.

After pilot counter regression, full run:
```powershell
python -u -m live_market.futures.strategy_equivalence_engine_v1_1.pipeline --all --step 100 --workers 2 --dataset-id trading-edge-dec04-frozen --run-dir logs/validation/strategy-v11-full --gzip --resume
```
Repeat exact command to resume. Worker count may change; all other run settings and source/dependency fingerprint must match. Checkpoints are per instrument, not per candle. Existing V1 incomplete runs cannot be imported. Each completed instrument has JSON and an anomaly file; SHA256 checks anomaly integrity. Summary JSON/CSV updated as results arrive. Partial worker temp files are overwritten on retry. If forcibly killed, RUNNING.lock may remain; remove it only after verifying all parent/worker processes have exited. Do not edit manifest/checkpoints to bypass validation. Use new run-dir for changed settings. Checkpoint JSON itself is not authenticated.

--anomalies all (default) preserves V1 exports; signals omits numeric records; none suppresses all records but retains counters. --gzip compresses per-instrument JSONL. --cache-rows bounds cached input rows per worker (default 50000, 0 disables retention); at most eight entries. Exact serialized row keys exclude eligibility only, which V1 preparation ignores. Cached frames are reused across policies within a worker, not across processes. V1 sampling, strategy evaluator, gap rules, proxy targets and tolerances remain unchanged. Proxy computation and timeframe lookup are precomputed, strategy slices constructed only when required. Unusual 1-minute alignment falls back to V1. No Decimal audit.

Parent heartbeat every 30 seconds with completed instruments, elapsed time and rough ETA after first completion; optional psutil RSS and system CPU. Per-instrument elapsed and CPU time/cache hits in summary. No intra-instrument checkpoint or candle-level ETA. Ctrl+C may wait for running workers to finish due to executor shutdown; avoid forced termination. Benchmark on separate run directories with workers 1,2,4; compare wall time and historical counters. Unit tests print V1/V1.1 timings on controlled synthetic fixtures only, never insert fabricated candles. Historical integration and Windows multiprocessing not tested in development. V1 limitations (conservative completed buckets, sampled strategy readiness, no exact production aggregation equivalence) remain.
