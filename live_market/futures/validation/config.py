from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
EXPECTED={'candles':5465227,'contract_definitions':5650,'statistics_events':5090032,'history_download_batches':13,'metadata_download_batches':28}
COLUMNS={'candles':'alias ts publisher_id instrument_id open high low close volume','contract_definitions':'publisher_id instrument_id ts_recv ts_event activation expiration min_price_increment contract_multiplier','statistics_events':'publisher_id instrument_id ts_recv ts_event ts_ref stat_type price quantity sequence update_action','history_download_batches':'job start end cost_units status rows','metadata_download_batches':'job cost_units status rows'}
# Known warning examples, not an exhaustive provider condition calendar.
DEGRADED=['2025-11-28','2026-01-31','2026-03-15','2026-03-16','2026-03-21','2026-04-10','2026-05-24','2026-11-01','2026-11-08','2026-11-15']
