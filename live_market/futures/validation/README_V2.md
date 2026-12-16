# Trading Edge metadata validator V2
Extract into C:\TradingEdge. Requires installed V1 and database framework V1. No existing files replaced. Run from project root in existing venv:

    python -m unittest live_market.futures.validation.tests.test_rules_v2 -v
    python -u -m live_market.futures.validation.pipeline_v2 --all

Reports: logs/validation/metadata-v2-*.json and .csv. Exit 1 on FAIL, 0 otherwise; WARN is not acceptance. Stop collectors first. No API requests, read-only repeatable-read transaction. Cache audit can take substantial time and disk reads; no temporary tables. V1 output is retained, superseded checks marked informational in V2 reports. Product reference values are candidates from supplied diagnostics, not independently exchange-certified. Lifecycle checks use first/last candle bounds and all applicable definition updates conservatively; may overflag. Statistics replay is diagnostic, not a production as-of reader; ambiguous ordering, reporting timestamps, freshness and deletions need further validation before strategy use. Cache checks exact row membership against current column order used by manager V2; missing legacy caches remain warnings, no reverse completeness proof. No live PostgreSQL integration test performed here. Do not use this report as authorization to trade.
