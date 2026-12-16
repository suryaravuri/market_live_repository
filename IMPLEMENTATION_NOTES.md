# StockScanner chart-led video update

This update changes only the YouTube presentation layer. Existing scanner indicator calculations and support/resistance validation files are preserved byte-for-byte.

## Changes
- Replaced the closing-price line image with OHLC candlesticks.
- Added EMA 20, EMA 50, and SMA 200 overlays when present in the existing indicator CSV.
- Added support/resistance shaded zones from existing zone CSV files. The chart displays only the nearest configured number per zone type to reduce clutter; source CSVs are not changed.
- Added volume, RSI, MACD histogram, ADX/+DI/-DI, and RVOL bar panels.
- Added compact multi-timeframe direction tiles and bullish/bearish score bars.
- Added configurable optional panels through `youtube/chart_settings.json`.
- Added `--chart-settings` and `--timeframe` workflow options.
- Changed displayed source timestamps to date and hour only (UTC); minutes and seconds are omitted. Candle interval data remains unchanged.
- Preserved English/Telugu narration, manual review gate, and disabled automatic publishing.

## Run
From `C:\\StockScanner` with the virtual environment active:

```powershell
python -m youtube.workflow --symbols AAPL MSFT NVDA --edition morning --render
```

Default chart timeframe is `1d`. Override it for a run:

```powershell
python -m youtube.workflow --symbols AAPL MSFT NVDA --edition morning --render --timeframe 1h
```

Edit `youtube/chart_settings.json` to switch individual overlays/panels on or off. `show_*` values are booleans. Use `max_zones_per_type` to control how many nearby support/resistance zones appear.

## Validation performed on this snapshot
- Python compilation passed for the modified modules.
- Chart image generation passed for AAPL, MSFT, and NVDA on all six supported timeframes (18 chart combinations).
- A custom optional-panel configuration and 1-hour chart override passed.
- Date/hour formatting test passed; minute/second text was absent.
- Frozen indicator and support/resistance baseline files were verified byte-for-byte unchanged.
- MP4 encoding was not executed in this environment because this archive contains no narration MP3 files. Run the command above on the Windows installation to generate the new MP4 drafts with its narration files and FFmpeg setup.
