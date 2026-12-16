"""Generate reviewable English and Telugu market-analysis script drafts.

Reads existing StockScanner CSV outputs. It does not create trade signals,
options recommendations, or upload content to YouTube.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

try:
    from .config import INDICATORS_DIR, OUTPUT_DIR, DEFAULT_SYMBOLS, TIMEFRAME_ORDER, ZONES_DIR, PRODUCTION_ZONES_DIR
except ImportError:  # support direct execution: python youtube/content_generator.py
    from config import INDICATORS_DIR, OUTPUT_DIR, DEFAULT_SYMBOLS, TIMEFRAME_ORDER, ZONES_DIR, PRODUCTION_ZONES_DIR


def _number(value, digits=2):
    try:
        n = float(value)
        if pd.isna(n):
            return "N/A"
        return f"{n:,.{digits}f}"
    except (TypeError, ValueError):
        return "N/A"


def _display_timestamp(value):
    """Format source timestamps as date + hour only; omit minutes and seconds."""
    try:
        stamp = pd.to_datetime(value, errors="coerce", utc=True)
        if pd.isna(stamp):
            return "time not available"
        return stamp.strftime("%b %d, %Y %I %p UTC")
    except Exception:
        return "time not available"


def _read_latest(path: Path):
    if not path.exists():
        return None
    df = pd.read_csv(path)
    if df.empty:
        return None
    if "timestamp" in df.columns:
        df["_sort_ts"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
        df = df.sort_values("_sort_ts", na_position="first")
    return df.iloc[-1].to_dict()


def load_symbol_data(symbol: str) -> dict:
    summary_path = INDICATORS_DIR / f"{symbol}_trend_summary.csv"
    if not summary_path.exists():
        raise FileNotFoundError(f"Trend summary not found: {summary_path}")
    summary_df = pd.read_csv(summary_path)
    if summary_df.empty:
        raise ValueError(f"Trend summary is empty: {summary_path}")
    summary = summary_df.iloc[-1].to_dict()
    frames = {}
    for tf in TIMEFRAME_ORDER:
        row = _read_latest(INDICATORS_DIR / f"{symbol}_{tf}_indicators.csv")
        if row:
            frames[tf] = row
    if not frames:
        raise FileNotFoundError(f"No timeframe indicator files found for {symbol}")

    zones = []
    for tf in TIMEFRAME_ORDER:
        path = ZONES_DIR / f"{symbol}_{tf}_zones.csv"
        if not path.exists():
            path = PRODUCTION_ZONES_DIR / f"{symbol}_{tf}_zones.csv"
        if path.exists():
            zdf = pd.read_csv(path)
            if not zdf.empty:
                for _, z in zdf.iterrows():
                    zones.append({
                        "timeframe": tf,
                        "type": str(z.get("ZONE_TYPE", "")),
                        "lower": _number(z.get("ZONE_LOWER")),
                        "upper": _number(z.get("ZONE_UPPER")),
                        "strength": str(z.get("STRENGTH", "N/A")),
                        "touch_count": str(z.get("TOUCH_COUNT", "N/A")),
                        "evidence": str(z.get("EVIDENCE_STATUS", "EXISTING_ZONE_OUTPUT")),
                    })
    options = []
    forecasts = []
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from database.db import connect
        with connect() as con:
            options = [dict(r) for r in con.execute(
                """SELECT h.* FROM options_analysis_latest l
                   JOIN options_analysis_history h ON h.analysis_id=l.analysis_id
                   JOIN securities s ON s.security_id=l.security_id
                   WHERE s.symbol=? ORDER BY h.created_at DESC LIMIT 10""", (symbol.upper(),)
            )]
            forecasts = [dict(r) for r in con.execute(
                """SELECT f.* FROM price_target_forecasts f JOIN securities s USING(security_id)
                   WHERE s.symbol=? ORDER BY f.calculated_at DESC LIMIT 4""", (symbol.upper(),)
            )]
    except Exception:
        options, forecasts = [], []
    return {"symbol": symbol, "summary": summary, "frames": frames, "zones": zones,
            "options": options, "forecasts": forecasts}


def _trend_rows(data):
    labels = {"1w": "Weekly", "1d": "Daily", "1h": "Hourly", "30m": "30-minute", "15m": "15-minute", "5m": "5-minute"}
    out = []
    for tf in TIMEFRAME_ORDER:
        row = data["frames"].get(tf)
        if not row:
            continue
        out.append((labels[tf], str(row.get("TREND", "N/A")), str(row.get("TREND_STRENGTH", "N/A")), row))
    return out


def build_script(data: dict, language: str, edition: str) -> str:
    symbol, s = data["symbol"], data["summary"]
    rows = _trend_rows(data)
    daily = data["frames"].get("1d", {})
    hourly = data["frames"].get("1h", {})
    price = _number(daily.get("close", hourly.get("close")))
    timestamp = _display_timestamp(daily.get("timestamp", hourly.get("timestamp", None)))
    trend = str(s.get("OVERALL_TREND", "Not available"))
    confidence = str(s.get("TREND_CONFIDENCE", "Not available"))
    tas = str(s.get("TAS_DIRECTION", "Not available"))
    tas_strength = str(s.get("TAS_STRENGTH", "Not available"))
    bull = _number(s.get("BULLISH_PERCENT"), 1)
    bear = _number(s.get("BEARISH_PERCENT"), 1)
    side = _number(s.get("SIDEWAYS_PERCENT"), 1)
    rsi = _number(daily.get("RSI_14"))
    adx = _number(daily.get("ADX_14"))
    rvol = _number(daily.get("RVOL_20"))
    ema20 = _number(daily.get("EMA_20"))
    ema50 = _number(daily.get("EMA_50"))
    macd_hist = _number(daily.get("MACD_HISTOGRAM"), 3)
    edition_en = "Pre-market preparation" if edition == "morning" else "After-market review"
    edition_te = "మార్కెట్ ప్రారంభానికి ముందు విశ్లేషణ" if edition == "morning" else "మార్కెట్ ముగిసిన తర్వాత సమీక్ష"

    if language == "en":
        lines = [
            f"# {symbol} — {edition_en}",
            "", "## Opening and disclaimer",
            f"Welcome. This is the {edition_en.lower()} for {symbol}, generated from the latest available StockScanner data.",
            "This is educational technical-market commentary, not financial advice. It is not a recommendation to buy, sell, or trade options. Please verify live prices and data before making any decision.",
            "", "## Overall multi-timeframe picture",
            f"The current overall classification is **{trend}** with **{confidence}** confidence.",
            f"The timeframe distribution is approximately {bull}% bullish, {bear}% bearish, and {side}% sideways.",
            f"The Trend Agreement Score direction is {tas}, with {tas_strength} agreement.",
            "", "## Timeframe readings",
        ]
        lines += [f"- {label}: {tr} ({strength} strength)." for label, tr, strength, _ in rows]
        lines += [
            "", "## Daily indicator snapshot",
            f"Latest daily close in the source file: ${price}. Bar timestamp: {timestamp}.",
            f"RSI 14: {rsi}. ADX 14: {adx}. Relative volume 20: {rvol}.",
            f"EMA 20: ${ema20}. EMA 50: ${ema50}. MACD histogram: {macd_hist}.",
        ]
        if data["zones"]:
            lines += ["", "## Support and resistance zones", "The following are algorithmically detected zones in the available CSV files; they are areas to monitor, not guaranteed turning points."]
            if any(z.get("evidence") == "STRUCTURAL_ONLY_NOT_PHASE2E_VALIDATED" for z in data["zones"]):
                lines.append("Some symbols/timeframes use the separate multi-symbol structural swing-cluster engine. Those zones are structural-only and have not passed the AAPL Phase 2E interaction-validation process.")
            for z in data["zones"][:12]:
                lines.append(f"- {z['timeframe']} {z['type']}: ${z['lower']}–${z['upper']} ({z['strength']}, clustered swing points: {z['touch_count']}).")
        else:
            lines += ["", "## Support and resistance zones", "Zone CSV files were not available to this script run, so no support/resistance levels are stated."]
        lines += [
            "", "## Forecast scenarios",
        ]
        if data.get("forecasts"):
            for f in data["forecasts"]:
                lines.append(f"- {f['horizon_days']} trading-day {f['target_direction']} scenario: ${_number(f['target_price'])} from ${_number(f['reference_price'])}; heuristic score {float(f['probability'])*100:.1f}%, NOT statistically calibrated.")
        else:
            lines.append("No saved forecast scenarios were available for this symbol.")
        lines += ["", "## Options and risk note"]
        if data.get("options"):
            for o in data["options"]:
                lines.append(f"- {o['strategy_type']} {o['option_symbol']} expiring {o['expiration']}, strike ${_number(o['strike'])}, bid/ask ${_number(o['bid'])}/${_number(o['ask'])}, breakeven ${_number(o['breakeven'])}, maximum premium risk ${_number(o['max_loss'])}. Research candidate only; quote feed: {o.get('provider')}.")
        else:
            lines.append("No current option-chain candidates were saved. This episode does not name a contract. Options can lose substantial value; review liquidity, implied volatility, event risk, and maximum loss independently.")
        lines += [
            "Options candidates are not validated trade recommendations. Verify quote freshness and contract liquidity before considering any position.",
            "", "## Closing",
            "That is the current technical snapshot. Conditions can change quickly, and lower timeframes can disagree with higher timeframes. Review the source report and your own risk plan before acting.",
        ]
    else:
        lines = [
            f"# {symbol} — {edition_te}",
            "", "## ప్రారంభం మరియు ముఖ్య గమనిక",
            f"నమస్కారం. {symbol} స్టాక్‌కు సంబంధించిన {edition_te} ఇది. StockScanner లో అందుబాటులో ఉన్న తాజా డేటా ఆధారంగా ఈ నివేదిక రూపొందించబడింది.",
            "ఈ వీడియో విద్యా ప్రయోజనాల కోసం మాత్రమే. ఇది ఆర్థిక సలహా కాదు; స్టాక్ కొనండి, అమ్మండి లేదా ఆప్షన్స్ ట్రేడ్ చేయండి అనే సిఫార్సు కాదు. ఏ నిర్ణయం తీసుకునే ముందు ప్రస్తుత మార్కెట్ ధరలు మరియు డేటాను తప్పనిసరిగా ధృవీకరించండి.",
            "", "## బహుళ టైమ్‌ఫ్రేమ్‌ల మొత్తం దిశ",
            f"ప్రస్తుత మొత్తం ట్రెండ్ వర్గీకరణ **{trend}**. కాన్ఫిడెన్స్ స్థాయి **{confidence}**.",
            f"టైమ్‌ఫ్రేమ్‌లలో సుమారు {bull}% బుల్లిష్, {bear}% బేరిష్, {side}% సైడ్‌వేస్‌గా ఉన్నాయి.",
            f"Trend Agreement Score దిశ {tas}; అంగీకార బలం {tas_strength}.",
            "", "## టైమ్‌ఫ్రేమ్ వారీగా ట్రెండ్",
        ]
        lines += [f"- {label}: {tr} (బలం: {strength})." for label, tr, strength, _ in rows]
        lines += [
            "", "## డైలీ ఇండికేటర్ వివరాలు",
            f"సోర్స్ ఫైల్‌లో తాజా డైలీ క్లోజ్ ధర: ${price}. క్యాండిల్ సమయం: {timestamp}.",
            f"RSI 14: {rsi}. ADX 14: {adx}. Relative Volume 20: {rvol}.",
            f"EMA 20: ${ema20}. EMA 50: ${ema50}. MACD Histogram: {macd_hist}.",
        ]
        if data["zones"]:
            lines += ["", "## సపోర్ట్ మరియు రెసిస్టెన్స్ జోన్లు", "క్రింది జోన్లు అందుబాటులో ఉన్న CSV ఫైళ్లలోని swing points ఆధారంగా గుర్తించబడ్డాయి. ఇవి గమనించాల్సిన ధర పరిధులు మాత్రమే; ఖచ్చితమైన మలుపులకు హామీ కాదు."]
            if any(z.get("evidence") == "STRUCTURAL_ONLY_NOT_PHASE2E_VALIDATED" for z in data["zones"]):
                lines.append("కొన్ని స్టాక్‌లు/టైమ్‌ఫ్రేమ్‌లకు వేరు multi-symbol swing-cluster విధానం ఉపయోగించబడింది. ఈ జోన్లు structural-only; AAPL Phase 2E interaction validation ద్వారా ఇంకా ధృవీకరించబడలేదు.")
            for z in data["zones"][:12]:
                lines.append(f"- {z['timeframe']} {z['type']}: ${z['lower']}–${z['upper']} ({z['strength']}, క్లస్టర్ swing points: {z['touch_count']}).")
        else:
            lines += ["", "## సపోర్ట్ మరియు రెసిస్టెన్స్ జోన్లు", "ఈ రన్‌లో Zone CSV ఫైళ్లు అందుబాటులో లేవు. అందువల్ల సపోర్ట్ లేదా రెసిస్టెన్స్ ధర స్థాయిలను పేర్కొనడం లేదు."]
        lines += [
            "", "## ధర లక్ష్యాల సన్నివేశాలు",
        ]
        if data.get("forecasts"):
            for f in data["forecasts"]:
                lines.append(f"- {f['horizon_days']} ట్రేడింగ్ రోజుల {f['target_direction']} సన్నివేశం: ${_number(f['target_price'])}; ఇది గణాంకపరంగా ధృవీకరించని heuristic అంచనా.")
        else:
            lines.append("ఈ స్టాక్‌కు సేవ్ చేసిన ధర లక్ష్య సన్నివేశాలు అందుబాటులో లేవు.")
        lines += ["", "## ఆప్షన్స్ మరియు రిస్క్ గమనిక"]
        if data.get("options"):
            for o in data["options"]:
                lines.append(f"- {o['strategy_type']} కాంట్రాక్ట్ {o['option_symbol']}, గడువు {o['expiration']}, స్ట్రైక్ ${_number(o['strike'])}, బిడ్/ఆస్క్ ${_number(o['bid'])}/${_number(o['ask'])}, బ్రేక్ ఈవెన్ ${_number(o['breakeven'])}, గరిష్ఠ ప్రీమియం రిస్క్ ${_number(o['max_loss'])}. ఇది పరిశోధన కోసం మాత్రమే.")
        else:
            lines.append("ప్రస్తుత options-chain అభ్యర్థులు సేవ్ చేయబడలేదు. అందువల్ల ఈ వీడియోలో నిర్దిష్ట కాంట్రాక్ట్ సూచించడం లేదు.")
        lines += [
            "ఆప్షన్స్‌లో గణనీయమైన నష్టం సంభవించవచ్చు. Liquidity, implied volatility, event risk మరియు గరిష్ఠ నష్టాన్ని పరిశీలించండి.",
            "", "## ముగింపు",
            "ఇది ప్రస్తుత టెక్నికల్ పరిస్థితుల సారాంశం మాత్రమే. మార్కెట్ పరిస్థితులు వేగంగా మారవచ్చు. తక్కువ టైమ్‌ఫ్రేమ్‌లు, ఎక్కువ టైమ్‌ఫ్రేమ్‌లతో విభేదించవచ్చు. ఏ చర్యకైనా ముందు సోర్స్ రిపోర్ట్ మరియు మీ రిస్క్ ప్లాన్‌ను పరిశీలించండి.",
        ]
    return "\n".join(lines) + "\n"


def generate(symbol: str, edition: str) -> list[Path]:
    data = load_symbol_data(symbol.upper())
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    out_dir = OUTPUT_DIR / stamp / edition / symbol.upper()
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for lang in ("en", "te"):
        script = build_script(data, lang, edition)
        path = out_dir / f"{symbol.upper()}_{edition}_{lang}_script.md"
        path.write_text(script, encoding="utf-8")
        paths.append(path)
    metadata = {
        "symbol": symbol.upper(), "edition": edition, "generated_at_utc": stamp,
        "languages": ["en", "te"], "review_required": True,
        "publish_automatically": False,
        "title_en": f"{symbol.upper()} Stock Analysis | Multi-Timeframe Technical Review",
        "title_te": f"{symbol.upper()} స్టాక్ విశ్లేషణ | బహుళ టైమ్‌ఫ్రేమ్ సమీక్ష",
        "description_en": "Educational technical analysis only. Not financial advice or a trade recommendation. Verify live market data before making decisions.",
        "description_te": "విద్యా ప్రయోజనాల కోసం మాత్రమే. ఇది ఆర్థిక సలహా లేదా ట్రేడింగ్ సిఫార్సు కాదు. నిర్ణయానికి ముందు ప్రస్తుత మార్కెట్ డేటాను ధృవీకరించండి.",
        "tags": [symbol.upper(), "stock market", "technical analysis", "multi timeframe", "options risk", "Telugu finance"],
        "source_timestamp": _display_timestamp(data["frames"].get("1d", {}).get("timestamp", None)),
        "source_trend": str(data["summary"].get("OVERALL_TREND", "not available")),
        "options_analysis_included": False,
    }
    meta_path = out_dir / "youtube_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    paths.append(meta_path)
    return paths


def main():
    parser = argparse.ArgumentParser(description="Create review-first bilingual YouTube script drafts.")
    parser.add_argument("--symbols", nargs="+", default=DEFAULT_SYMBOLS)
    parser.add_argument("--edition", choices=["morning", "evening"], default="evening")
    args = parser.parse_args()
    failures = 0
    for symbol in args.symbols:
        try:
            paths = generate(symbol, args.edition)
            print(f"\n{symbol}: created {len(paths)} draft files")
            for path in paths:
                print(f"  {path}")
        except Exception as exc:
            failures += 1
            print(f"{symbol}: ERROR: {type(exc).__name__}: {exc}")
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
