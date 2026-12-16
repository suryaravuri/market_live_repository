# StockScanner YouTube workflow (review-first release)

The channel plan is bilingual (English and Telugu), initially focused on US stocks/options. This package creates technical-analysis script drafts from StockScanner CSV outputs. It is deliberately **manual-review-first**.

## Current working features

1. Reads each symbol's `data/indicators/{SYMBOL}_trend_summary.csv` and timeframe indicator CSVs.
2. Optionally reads support/resistance zone CSVs from `data/support_resistance/zones/` when present.
3. Generates English and Telugu Markdown scripts and bilingual YouTube metadata.
4. Converts scripts into plain narration text for human recording.
5. Creates a scene-by-scene storyboard JSON.
6. Creates a review thumbnail (requires Pillow).\n7. Renders a chart-led 16:9 MP4 with OHLC candlesticks, moving-average overlays, support/resistance zones, and optional indicator bar panels.
7. Checks metadata readiness for manual review.

## Not enabled in this release

- Cloud text-to-speech: no provider has been selected or authorized.
- Automatic publishing remains disabled; MP4 files are review drafts only.
- YouTube API upload or scheduled publishing: deliberately disabled. Do not enable until several weeks of successful manual testing and explicit owner approval.
- Options-chain/strategy analysis: this package does not infer calls, puts, spreads, strikes, expirations, targets, or stops. The script explicitly says when validated options outputs are unavailable.
- Automatic translation review: Telugu drafts are generated from the built-in Telugu template; a fluent human should review financial terminology before recording.

## Setup

From the project root on Windows:

```powershell
python -m pip install -r requirements.txt
```

## Generate a draft package

After the latest indicator and trend-summary CSVs have been generated:

```powershell
python -m youtube.workflow --symbols AAPL --edition evening --render
```

For pre-market preparation:

```powershell
python -m youtube.workflow --symbols AAPL MSFT NVDA --edition morning
```

Output is written under `youtube/output/`. Each run creates a timestamped folder with English/Telugu scripts, narration text, storyboards, metadata, and a thumbnail. Review every output before recording or using it publicly.

You can also run individual stages:

```powershell
python -m youtube.content_generator --symbols AAPL --edition evening
python -m youtube.voice_generator "path\to\AAPL_evening_en_script.md"
python -m youtube.video_creator "path\to\AAPL_evening_en_script.md"
python -m youtube.thumbnail_creator "path\to\youtube_metadata.json"
```



## Chart presentation and optional panels

The renderer reads existing OHLC, indicator, and zone CSV outputs. It does not recalculate or modify scanner indicators or support/resistance zones.

Default chart settings are in `youtube/chart_settings.json`. Set any `show_*` value to `false` to hide that panel or overlay. Available options include:

- `show_candlesticks`
- `show_support_resistance`, `show_zone_labels`, `max_zones_per_type` (nearest zones are shown to avoid chart clutter)
- `show_ema20`, `show_ema50`, `show_sma200`
- `show_volume`, `show_rsi`, `show_macd`, `show_adx`, `show_rvol`
- `show_timeframe_trend`, `show_bull_bear_scores`
- `chart_timeframe` (`5m`, `15m`, `30m`, `1h`, `1d`, `1w`)
- `lookback_bars` (20–500)

The default is a 90-bar daily chart. Example: to render an hourly chart, edit `chart_timeframe` to `1h`, or override it on the command line:

```powershell
python -m youtube.workflow --symbols AAPL MSFT NVDA --edition morning --render --timeframe 1h
```

Use a separate settings file if you want a different layout without changing the default:

```powershell
python -m youtube.workflow --symbols AAPL --edition evening --render --chart-settings "config\\my_chart_settings.json"
```

Chart x-axis labels show date and hour only (UTC); minutes and seconds are omitted. Candle intervals themselves remain unchanged. Support/resistance zones are displayed only when a corresponding zone CSV exists. Structural-only zones are visually lighter than zones in the existing support/resistance output; the chart does not imply that structural-only zones have passed Phase 2E validation.
\n## Important data and publishing safeguards

- The generator reports the timestamp of the source daily bar; it does not claim that the data is live.
- If zone CSVs are missing, no support/resistance levels are invented.
- No options strategy is invented when options-chain analysis is absent.
- This is technical commentary, not financial advice or a trade recommendation.
- `youtube_publisher.upload_video()` raises an error by design. Upload and scheduling remain off.
- Keep real credentials in your local `.env` file. Never include `.env` in a ZIP shared with anyone. Use `.env.example` as the safe template.

## Next decisions required for a fully rendered video pipeline

Before adding actual narration and MP4 rendering, choose the TTS provider/voice for English and Telugu, preferred video format and branding, and whether to use local FFmpeg or a cloud video renderer. YouTube upload also requires channel ownership/OAuth setup and explicit approval after the manual test period.


## Trading Edge Episode 1 — index market overview

A separate Episode 1 generator is included for the US/India index overview. It does
not replace the existing per-stock scanner workflow and does not fetch or infer
market prices.

1. Review/edit `youtube/episode_01_market_inputs.json`.
2. From the `StockScanner` project root, run:

```powershell
python -m youtube.episode_one
```

The command creates separate English and Telugu scripts, narration text, storyboards,
and YouTube metadata under `youtube/output/episode_01_20261208/`. The storyboard
uses the requested presenter-left / charts-right layout. It prepares production
assets only; it does not render an MP4 or generate audio.

The supplied Dow Jones values (507.98 and 517.97) are retained as reference values,
but the instrument and units must be verified before they are presented as Dow Jones
index levels. NVIDIA, Apple, and Tesla are named for coverage; no stock prices or
technical levels are invented.
