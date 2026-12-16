# Trading Edge — Indicator Numerical Certification Engine V1

Version 1.0.0. Additive research package; no modification of production code, trades, orders, backtests, databases, or evidence approvals. Historical certification and financial backtesting remain **BLOCKED**, even if all numerical checks pass.

## Install

Extract the ZIP into `C:\TradingEdge`. Only the new directory `live_market\futures\indicator_numerical_certification_engine_v1\` is included. Do not replace your existing `live_market` directory. Requires the installed Trade-Event Aggregation Engine V2 (latest corrected release), V1, Unified Indicator Engine V1.1 and V1, Historical Data Reconciliation V1.1 and its original audit module, Session Calendar V1/V2, Session Continuity V1, Historical Evidence V1 and Certification V2, Historical Certification V1, Contract Specification V1, Production Aggregation, Aggregation Contract, Strategy Readiness and Strategy Equivalence V1/V1.1, existing production futures analysis/strategies and database connection pool. Uses existing pandas and NumPy; tested in isolation against the supplied source archives (Python 3.12.16, pandas 2.2.3; actual deployment versions recorded at runtime). No extra dependencies or Databento client calls required. Do not downgrade pandas to reproduce a numerical bug.

## Windows PowerShell commands

```powershell
cd C:\TradingEdge
.\.venv\Scripts\Activate.ps1
Test-Path .\live_market\futures\indicator_numerical_certification_engine_v1\pipeline.py
python -m unittest live_market.futures.indicator_numerical_certification_engine_v1.test_engine -v
python -u -m live_market.futures.indicator_numerical_certification_engine_v1.pipeline --offline --run-dir logs/validation/indicator-cert-v1-offline
```

Offline only: checks the 64 authentic archived windows, no database read. Actual historical replay: use the existing full reconciliation report. The original V2 ES archive identifies exactly 357,802 rows and SHA256 `7a42c050a15d237979b5d0d47b86a88ff5756d0e9dd46c2454ce03ee600df54b`. Any other ES input is rejected rather than silently matched. Source archive used pandas 3.1.2; a version difference is reported rather than forcing a library change.

### ES targeted regression run

```powershell
Test-Path .\logs\validation\reconciliation-full-v1_1\summary.json
python -u -m live_market.futures.indicator_numerical_certification_engine_v1.pipeline `
  --symbols ES.c.0 `
  --reconciliation-summary logs/validation/reconciliation-full-v1_1/summary.json `
  --dataset-id trading-edge-dec04-frozen `
  --run-dir logs/validation/indicator-cert-v1-es `
  --workers 1 --step 100 --resume
```

### Five-instrument pilot

```powershell
python -u -m live_market.futures.indicator_numerical_certification_engine_v1.pipeline `
  --symbols ES.c.0 GC.n.0 CL.c.0 NG.c.0 MNG.c.0 `
  --reconciliation-summary logs/validation/reconciliation-full-v1_1/summary.json `
  --dataset-id trading-edge-dec04-frozen `
  --run-dir logs/validation/indicator-cert-v1-pilot `
  --workers 2 --step 100 --resume
```

### Full 16 instruments (after reviewing ES and pilot)

```powershell
python -u -m live_market.futures.indicator_numerical_certification_engine_v1.pipeline `
  --all `
  --reconciliation-summary logs/validation/reconciliation-full-v1_1/summary.json `
  --dataset-id trading-edge-dec04-frozen `
  --run-dir logs/validation/indicator-cert-v1-full `
  --workers 2 --step 100 --resume
```

On the user's 4-core/8-thread, ~16GB RAM machine, start with 1 worker for ES and 1–2 for pilot/full. Workers 1–4 are accepted. A worker uses one instrument at a time, one contract segment and policy/profile at a time. Output is flushed at segment/profile completion and per instrument. The workload is substantially more extensive than V2's ES-only numerical check; do not expect a quick run. No measured full-data runtime is claimed. `--step` only changes mature **strategy** sample spacing; numerical comparisons are exhaustive for every admitted bucket regardless of step. A larger step can speed strategy sampling, but use a new run directory if changing it. Monitor CPU/RAM with `Get-Process python* | Select-Object Id,CPU,WorkingSet64`.

## Numerical contract

The existing V2 aggregation selections are unchanged. For each instrument, audit all 4 × 4 × 4 = 64 policy/profile/timeframe combinations:

- Aggregations: strict, observed_event, evidence_aware, production.
- Continuity: session_reset, contract_retention, gap_sensitive, evidence_aware.
- Frames: 1, 5, 15, 60 minutes; no zero-volume or forward-filled synthetic candles.
- Existing V2 boundaries, constituent-minute coverage and evidence registry are reused. The production aggregation is the V2 session-local call to actual production `completed()`, not a claim of whole live pipeline equivalence. No historical gap is promoted to verified closure. Gap-sensitive/evidence-aware are deliberately identical under the current fail-closed evidence registry; these are not independently certified evidence policies.
- Mandatory contract identity transition resets (publisher_id + instrument_id); even returning to an old ID creates a new contiguous segment. The V2 profile's indicator reset logic is reused. Rolling support/resistance and relative volume exclude the current bar; Bollinger includes it. Legacy first-observation EWM plus min_periods is retained, not canonical SMA initialization. RSI first delta and 50 for all-flat gain/loss; ATR first true range is high-low; population BB window 20, two standard deviations. The canonical SMA profile is not compared here because V2 actually runs the legacy-EWM profile; this is a V2 identical-input certification, not a rerun of the distinct canonical policy.
- All 18 Unified V1.1 indicator values: EMA9/12/20/26/50/200, RSI, ATR, MACD/signal/histogram, prior-window support/resistance/RVOL, BB middle/upper/lower, Engine aggregate-typical-price VWAP. Also compare **minute-derived session_vwap** used by the actual strategy evaluator (19 fields). Engine.vwap resets for indicator reset and session boundaries; strategy session_vwap resets only at session and contract boundaries, independent of indicator profile, using original minute typical price × volume. Compare upstream V2 session VWAP with an independent compensated-running-sum reference at the last observed constituent minute. Both remain OHLCV approximations, not trade-tape VWAP.
- For each reset sequence three paths consume the same OHLCV, timestamps, reset partition and identity: original Pandas formulas, independent batch stable reference, existing V1.1 streaming Engine. The batch path uses vectorized Pandas EWM and rolling formulas for non-BB, separate shifted two-pass population variance over NumPy windows for BB, and independent compensated VWAP. Production formulas are regression-tested against the actual `futures_analysis.analyze`. No replacement of production formulas or tolerance.
- Strict absolute threshold `abs(a-b) > 1e-8`, relative tolerance zero, missing vs finite mismatch, both missing separately counted. No pass based only on both missing. Report no-finite coverage separately (e.g., EMA50 on session-reset 60m). For price-unit indicators, report max error/tick, counts >= one tick, and diagnostic nearest tick differences; RSI and RVOL are dimensionless. Tick checks never waive a strict mismatch. Rounding uses NumPy nearest-even, not a trading order rounding contract.
- Every strict mismatch gets exact timestamp/cutoff, contract identity, session, aggregation, profile, frame, field, methods, values, tolerance, error, tick size and price-unit tick error. Bollinger mismatches include actual 20-close windows and independent 80-digit Decimal reference/error verdicts for the three methods. Decimal is targeted at BB mismatch windows and all original ES cases; not an expensive full Decimal audit of all non-BB indicators.

## Original ES regression evidence

Bundled `es_regression_cases.json` preserves all 64 original V2 records (4 policies × 8 1m timestamps × upper/lower) from the actual user-provided `trade-event-v2-es-regression-review.zip`, including original manifest, original numeric values and input windows, member and archive SHA256. Window endings: 2026-11-04 21:49, :50, :51, :52, :53, :54, :56, :57 UTC. No historical candles were invented.

Independent 80-digit Decimal calculations consume exact binary input floats; ES quarter-point inputs are exactly representable. The archived Pandas values exceed the fixed tolerance in 64/64 cases, while stable batch and saved V1.1 stream satisfy it in all 64. The maximum saved Pandas error against Decimal is approximately 1.1420173e-8; the maximum stable batch and saved streaming error against Decimal is approximately 4.19e-13. This is consistent with accumulated floating-point rolling variance error in the unshifted Pandas path; no claim that the Pandas source's internal implementation is proved defective by the windows alone. A rolling calculation on an isolated 20-row window cannot reproduce state accumulated over the original complete session.

Run the historical ES replay to regenerate the actual full session-local sequence. Every one of the 64 keys is explicitly required, even if now under tolerance. Reports distinguish count found, exact window match, original >1e-8 mismatch reproduced, exact numeric match to the saved values, stable-vs-stream pass and Decimal verdict. Different library versions may reproduce the timestamp/window without reproducing the old error; this is a documented non-reproduction, not a silent pass.

## Strategy sensitivity and causal replay

Reuses original breakout, EMA20 pullback and EMA50 pullback evaluator through Strategy Equivalence and Strategy Readiness adapters. No invented strategy rules or financial performance. Same cutoffs and same aggregate OHLCV for all three paths. Select mature EMA50-available candidates across all four frames, sample every step, also instrument segment first/last and all archived ES case cutoffs and non-BB numerical anomaly availability cutoffs. BB errors are fully exported even if not strategy-sampled, because current production evaluator does not consume BB. Actual evaluation performs its own readiness, stale timeframe and confirmation rules. Compare complete strategy results, including readiness, score, signal, reason, checks, actionability, proposed entry/stop/targets and qualification; export differences plus indicator values.

Historical prefix checks use two actual observed prefixes per contract (positions 121/1701 if available) and re-run V2 aggregation and both calculations, including independently recalculated source minute VWAP. Verify exact bucket membership, OHLCV/contract/session, warmup/reset age, indicators to fixed absolute tolerance, and exact strategy outputs; all selected rows require last observed minute end <= bucket end <= cutoff. At every strategy sampling cutoff only elapsed buckets are exposed; prior 1m bar is withheld across reset boundaries. Prefix checks are bounded samples, not an exhaustive prefix audit or proof of complete historical coverage.

## Reports and resume

Each run directory contains:
- `manifest.json` (version, source/dependency hash, Python/pandas/numpy, dataset, expected fingerprints/rows, evidence hashes, strategy step, tolerance).
- `<alias>.json` (counts, maximum strict errors + timestamps/values and tick impact, per-method deterministic SHA256 fingerprints, no-finite comparisons, historical ES case counts, numerical checks, elapsed worker time).
- `<alias>.jsonl.gz` (all strict numerical mismatches, ES archived/replayed/missing cases, strategy differences, prefix failures). No silent anomaly cap. Use the gzip file without decompressing to disk via Python `gzip.open(...,'rt',encoding='utf-8')`.
- `<alias>.checkpoint.json` (SHA256 of exact report and compressed event file). Resume re-reads current PostgreSQL candle data in read-only repeatable-read transaction, verifies frozen fingerprint and row count, checks outputs and complete config before reuse. Changed source, environment, evidence, dataset, step or symbols require new directory; worker count may change. A failed instrument has no new valid checkpoint; successful instruments are persisted immediately. If a run is interrupted, confirm no process is still running before manually removing a stale `run.lock`; never remove it during an active run.
- `summary.json` and `metrics.csv` updated after every instrument, including failed instruments, aggregate counts, gates and wall-clock elapsed. `metrics.csv` contains numeric counts and maximum-error records; exact mismatch/strategy events are JSONL gzip.
- Offline only: `es_saved_cases.json`, `es_saved_cases.csv`.

Bundled `reports/` contains offline reference results and unit test log produced from the provided source archives; these are **not** full historical database certification reports. For review after ES/pilot, zip the run directory excluding transient locks/temp files. Send summary, manifest, metrics, per-instrument reports, gzip anomaly files and checkpoints.

## Mandatory status

`EVIDENCE_REVIEW_ONLY` means run completed, not certified. `INCOMPLETE` means missing/failed instruments. Check individual gates and actual finite coverage. Numerical equivalence cannot be inferred from rows where both sides are uninitialized, and completion of five pilot instruments is not completion of all 16. Production equivalence, historical data acceptance, evidence certification and financial backtesting remain blocked unconditionally. No paid API calls, no DB modifications or repair, no fabricated historical candles/evidence. The user must run the pipeline against their frozen PostgreSQL data to establish historical results; the packaged offline proof does not claim historical replay occurred.
