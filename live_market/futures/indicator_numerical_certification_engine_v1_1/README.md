# Trading Edge — Indicator Numerical Certification Engine V1.1

Additive research package. **Never authorizes financial backtesting.** Extract into `C:\TradingEdge`. Only `live_market\futures\indicator_numerical_certification_engine_v1_1\` is included. Retain V1 and all existing packages and production files. Requires the existing Indicator Numerical Certification Engine V1 and its dependencies (including the authentic 64 ES fixtures, Trade-Event Aggregation V2, Unified Indicator V1.1, Session Calendar V2, Session Continuity, reconciliation, evidence and strategy readiness/equivalence engines). Uses existing NumPy/Pandas; no DBN import or new paid APIs. The historical reader is unchanged: repeatable-read read-only PostgreSQL transaction against frozen reconciled candle data. No database writes or repairs.

## What changed

- All 64 policy/profile/timeframe combinations per instrument, all 19 indicator/VWAP fields, all three pairs of calculators, all finite/absent-value comparisons, all exact max errors, tick diagnostics and numerical fingerprints retained. Original absolute tolerance remains **1e-8**, relative tolerance zero. Original Pandas path still audited even when stable reference passes. No fabricated historical data or evidence.
- All 16 actual V1 ES prefix failures (2026-06-19 02:02 UTC, evidence-aware aggregation, four profiles × four frames) are preserved under `evidence/`. Both expected and actual were empty. The type-sensitive comparison of empty metadata columns was a false failure. V1.1 ignores only empty-column dtype differences when **all methods** have zero rows and valid schema. Nonempty metadata, warmup and indicators are still checked exactly/as V1; a nonempty/empty mismatch still fails. Count empty-equal results separately. Offline tests reproduce the shape of all 16 errors; actual historical zero-failure status still requires your local replay.
- V1 aggregation construction is reused: strict/evidence-aware/observed derive from the same V2 bucket inventory, and the actual production completed() remains independently invoked. After that, group only aggregates with exact same frame values, index, dtype and signed-zero representation, and the exact V2 reset-reason vector. Each identical group calculates once, but every logical context is counted and independently fingerprinted with the identical V1 serialization. Group prefix calculations independently. Strategy evaluation is shared only when all four frame group IDs and anomaly sample cutoffs agree; strategy output/counters remain per context. No group chosen merely because policy names are similar. Memory is bounded by one contract segment's unique groups (can be larger than V1). Start with 1 worker; raise to 2 only if memory permits.
- Independent 80-digit Decimal adjudication uses a bounded 32,768-window LRU keyed by exact ordered hexadecimal binary-float representations. Each distinct window computed independently on cache miss, with identical V1 Decimal error strings and strict verdicts. Cache cleared per instrument; individual values and pair errors remain distinct.
- Lossless compact bundles group identical contexts and comparison pairs for a row (both Bollinger fields can share candle metadata). Reconstruction yields the original V1 per-comparison event **multiset**; event order differs. No global disk database or unbounded deduplication cache. Where aggregate/reset sequences differ, equal records across independent groups may remain separate; this preserves evidence and bounds memory. Full mode expands compact bundles directly to original V1 JSONL events. Summary mode explicitly omits detailed *legacy Pandas vs stable/stream Bollinger* events only; all comparisons, Decimal adjudication, maximum errors, counts, fingerprints, ES archived/replayed/missing, non-BB and stable-vs-stream anomalies, strategy differences and prefix failures retained. Summary omissions are counted and cannot be restored without replay. **Compact is default and recommended.**
- Original V1 ES report preserved byte-for-byte (gzip) under `evidence/es_v1_baseline.json.gz` with source/archive SHA256. The 64 ES archived windows are used directly from V1; no duplicate or modified fixture. At historical ES completion, compare full V1 baseline to V1.1: counts (excluding intentional prefix failure/empty counters), maximum errors, fingerprints, missing coverage, numerical checks, original saved cases. Matching dataset fingerprint, dataset ID, step, tolerance, evidence and Pandas/NumPy versions are required; otherwise report NOT_COMPARABLE. Original prefix failure count may only improve; separate prefix gate must pass. An ES mismatch is reported and keeps its V1 regression gate false, never silently passed. Other instruments have no historical V1 baseline provided; the offline full-matrix V1 regression is separate.
- Per-instrument checkpoint/resume reused, verifies report + anomaly gzip + review sample SHA256 as well as frozen input fingerprint, row count, run config, source/version and evidence. Use **new V1.1 run directories**, not V1. Changing export, step or other semantic options requires new directory. Worker count may change. `review.zip` is rebuilt after each completion; contains summary, manifest, metrics, per-symbol reports, checkpoints and bounded review samples. It deliberately excludes bulky anomaly streams and is not a resume archive. Keep entire run locally. Every ES saved/replayed/missing event is included in review regardless of sample cap.

## PowerShell execution

```powershell
cd C:\TradingEdge
.\.venv\Scripts\Activate.ps1
Test-Path .\live_market\futures\indicator_numerical_certification_engine_v1_1\pipeline.py
python -m unittest live_market.futures.indicator_numerical_certification_engine_v1.test_engine live_market.futures.indicator_numerical_certification_engine_v1_1.test_engine -v
python -u -m live_market.futures.indicator_numerical_certification_engine_v1_1.pipeline --offline --run-dir logs/validation/indicator-cert-v1_1-offline
python -u -m live_market.futures.indicator_numerical_certification_engine_v1_1.benchmark --output logs/validation/indicator-cert-v1_1-benchmark.json
```

### ES first (compact lossless, baseline regression)

```powershell
python -u -m live_market.futures.indicator_numerical_certification_engine_v1_1.pipeline `
  --symbols ES.c.0 `
  --reconciliation-summary logs/validation/reconciliation-full-v1_1/summary.json `
  --dataset-id trading-edge-dec04-frozen `
  --run-dir logs/validation/indicator-cert-v1_1-es `
  --workers 1 --step 100 --export compact --resume
```

Keep `--step 100` for exact comparisons with the original V1 ES run. All numerical comparisons are independent of the strategy sampling step. Choose `--export full` for expanded anomalies or `--export summary` only if loss of legacy Bollinger row detail is explicitly acceptable; use a different run directory. Optional `--gzip-level 1` for compression speed; default 6. Review sample count default 100 per non-numerical event kind, 20 numerical bundles per alias, and all mandatory ES events; `--review-samples 0` keeps ES events. The full run directory retains the selected export, not just review samples.

### Five-symbol pilot after ES passes

```powershell
python -u -m live_market.futures.indicator_numerical_certification_engine_v1_1.pipeline `
  --symbols ES.c.0 GC.n.0 CL.c.0 NG.c.0 MNG.c.0 `
  --reconciliation-summary logs/validation/reconciliation-full-v1_1/summary.json `
  --dataset-id trading-edge-dec04-frozen `
  --run-dir logs/validation/indicator-cert-v1_1-pilot `
  --workers 2 --step 100 --export compact --resume
```

### Full 16-symbol run after pilot review

```powershell
python -u -m live_market.futures.indicator_numerical_certification_engine_v1_1.pipeline `
  --all `
  --reconciliation-summary logs/validation/reconciliation-full-v1_1/summary.json `
  --dataset-id trading-edge-dec04-frozen `
  --run-dir logs/validation/indicator-cert-v1_1-full `
  --workers 2 --step 100 --export compact --resume
```

New directories deliberately do not reuse V1 or earlier pilot checkpoints because configs/symbols differ. If a run is interrupted, confirm no worker is running before removing a stale run.lock. Run from root so installed dependencies resolve.

### Review and lossless expansion

Share only `logs\validation\indicator-cert-v1_1-es\review.zip` (or the pilot equivalent). Do not delete local compressed anomaly evidence. Compact export is JSONL gzip with numerical_bundle records; full export is V1-style JSONL. To convert compact to full in another local file (requires disk space):

```powershell
python -m live_market.futures.indicator_numerical_certification_engine_v1_1.export `
  logs/validation/indicator-cert-v1_1-es/ES.c.0.jsonl.gz `
  logs/validation/indicator-cert-v1_1-es/ES.c.0.expanded.jsonl.gz
```

Expand only a compact/full run; summary omitted detail is irrecoverable with expansion. Destination must not exist. Each bundle lists exact contexts, shared row metadata, fields, per-field Decimal reference and exact ordered window, and the exact pairwise values/absolute/tick errors. Each context × field × pair expands to the exact V1 logical record, not a rounded or sampled substitute. Pairwise aggregate counters continue to count logical records.

## Reports and certification

Same V1 manifest/summary/metrics per-alias report/checkpoint layout, plus `<alias>.review.jsonl` and `review.zip`. Report separates logical export records vs physical records, omitted legacy records, bytes, cache hits/misses, logical vs unique aggregation/indicator/strategy groups. Timings and synthetic benchmark are separate from numeric results.

Bundled reports contain the offline synthetic benchmark and combined unit test log. Synthetic unit fixtures are intentionally labeled and never loaded as historical candles. Actual V1 ES observed 357,802 rows, 126,543,663 finite stable comparisons, zero stable numerical/strategy differences, 64 exact historical ES cases, 16 empty-prefix failures and 84 no-finite-coverage combinations. V1.1 does not claim a historical run here. Benchmark measured speed/size on small synthetic workloads (including injected errors); is not a forecast of full ES runtime/size. Actual historical comparison against the preserved baseline requires your local frozen data and same Pandas/NumPy versions.

All historical certification and financial backtesting gates remain blocked even if numeric gates pass. Distinguish finite comparisons from unavailable warmup; no-finite fields are not certified. Evidence-aware behavior remains conservative from V1/V2. No production changes, no API requests, no fabricated evidence/candles, no database modifications.
