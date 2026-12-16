"""Generate Trading Edge Episode 1 scripts and production assets.

Uses only the manually supplied values in youtube/episode_01_market_inputs.json.
Does not fetch market prices, create trade signals, or publish videos.
Run from the project root:
    python -m youtube.episode_one
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
DEFAULT_INPUTS = HERE / "episode_01_market_inputs.json"
DEFAULT_OUTPUT = HERE / "output" / "episode_01_20261208"


def load_inputs(path: Path = DEFAULT_INPUTS) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    required = ("S&P 500", "Nasdaq", "Dow Jones", "NIFTY 50", "BANK NIFTY")
    missing = [name for name in required if name not in data.get("markets", {})]
    if missing:
        raise ValueError(f"Missing market inputs: {', '.join(missing)}")
    return data


def fmt(value) -> str:
    return f"{float(value):,.2f}".rstrip("0").rstrip(".") if isinstance(value, float) else f"{value:,}"


def market_lines(data: dict, language: str) -> list[str]:
    m = data["markets"]
    if language == "en":
        return [
            f"S&P 500 — Support: {fmt(m['S&P 500']['support'])}; Resistance: {fmt(m['S&P 500']['resistance'])}.",
            f"Nasdaq — Support: {fmt(m['Nasdaq']['support'])} points; Resistance: {fmt(m['Nasdaq']['resistance'])} points.",
            f"Dow Jones — Reference level one: {fmt(m['Dow Jones']['reference_level_1'])}; reference level two: {fmt(m['Dow Jones']['reference_level_2'])}. Verify the instrument and units before presenting these as Dow Jones index levels.",
            f"NIFTY 50 — Support: {fmt(m['NIFTY 50']['support'])}; Resistance: {fmt(m['NIFTY 50']['resistance'])}.",
            f"BANK NIFTY — Support: {fmt(m['BANK NIFTY']['support'])}; Resistance: {fmt(m['BANK NIFTY']['resistance'])}.",
        ]
    return [
        f"S&P 500 — Support: {fmt(m['S&P 500']['support'])}; Resistance: {fmt(m['S&P 500']['resistance'])}.",
        f"Nasdaq — Support: {fmt(m['Nasdaq']['support'])} Points; Resistance: {fmt(m['Nasdaq']['resistance'])} Points.",
        f"Dow Jones — మొదటి Reference Level: {fmt(m['Dow Jones']['reference_level_1'])}; రెండవ Reference Level: {fmt(m['Dow Jones']['reference_level_2'])}. వీటిని Dow Jones Index Levels‌గా చూపించే ముందు Instrument మరియు Units నిర్ధారించండి.",
        f"NIFTY 50 — Support: {fmt(m['NIFTY 50']['support'])}; Resistance: {fmt(m['NIFTY 50']['resistance'])}.",
        f"BANK NIFTY — Support: {fmt(m['BANK NIFTY']['support'])}; Resistance: {fmt(m['BANK NIFTY']['resistance'])}.",
    ]


def build_script(data: dict, language: str) -> str:
    date = datetime.strptime(data["recording_date"], "%Y-%m-%d").strftime("%B %d, %Y")
    markets = data["markets"]
    stocks = ", ".join(data["stocks_to_cover"])
    levels = market_lines(data, language)

    if language == "en":
        sections = [
            ("SCENE 1 — INTRODUCTION (0:00–0:30)", [
                "Hello everyone! Welcome to Trading Edge.",
                "Your destination for smart trading ideas, market analysis, and better trading decisions.",
                "In today's episode, we'll cover the US stock market, the Indian stock market, important intraday levels, weekly market outlook, and options trading education. Let's get started!"
            ]),
            ("SCENE 2 — US MARKET OVERVIEW (0:30–2:00)", [
                "Let's begin with the US stock market. We'll focus on the S&P 500, Nasdaq, and Dow Jones.",
                *levels[:3],
                f"Now let's look at three stocks: {stocks}. For each one, monitor price action, trading volume, the previous session's high and low, and its own support and resistance. No individual stock prices or levels were supplied for this episode, so we will not display invented values.",
                "A strong opening does not guarantee that prices will continue in the same direction. Wait for price-action and volume confirmation before considering a trade."
            ]),
            ("SCENE 3 — INDIAN MARKET OVERVIEW (2:00–3:30)", [
                "Now let's move to the Indian stock market. Our primary focus is NIFTY 50 and BANK NIFTY.",
                *levels[3:],
                "These are reference levels, not guaranteed reversal points. Watch for a confirmed breakout, breakdown, rejection, or consolidation before considering an entry."
            ]),
            ("SCENE 4 — INTRADAY TRADING STRATEGY (3:30–5:00)", [
                "Let's discuss a simple intraday approach: breakout and retest.",
                "Step one: Identify an important support or resistance level. Step two: Wait for a candle to close beyond that level. Step three: Look for a retest and confirmation. Step four: Define your stop-loss before entering. Step five: Set a target based on your risk-to-reward plan.",
                "For example, if your planned risk is 100 points, a two-to-one reward-to-risk target would be 200 points. This is an educational example, not a signal for any index.",
                "Avoid chasing sudden price movements. Discipline and risk management matter more than the number of trades you take."
            ]),
            ("SCENE 5 — OPTIONS TRADING EDUCATION (5:00–6:30)", [
                "A CALL option generally benefits from an increase in the underlying asset's price, while a PUT option generally benefits from a decrease.",
                "Options prices are also affected by strike price, expiry, implied volatility, and the option Greeks. Review open interest, volume, bid-ask spread, liquidity, and maximum possible loss.",
                "For option buyers, time decay can reduce an option's value even when the underlying market moves sideways. Do not buy options simply because they look inexpensive.",
                "This episode does not identify a specific option contract, strike, expiry, entry, or target."
            ]),
            ("SCENE 6 — WEEKLY MARKET OUTLOOK (6:30–7:30)", [
                "For the weekly outlook, review weekly highs and lows, moving averages, economic announcements, and earnings events.",
                "Scenario one: If price breaks resistance and holds above it, watch for confirmation of bullish momentum. Scenario two: If price breaks support and stays below it, watch for bearish continuation.",
                "If neither scenario develops, staying out of the market is also a valid decision."
            ]),
            ("SCENE 7 — CLOSING AND DISCLAIMER (7:30–8:00)", [
                "That's today's market outlook from Trading Edge. Analyze the market, plan your trade, manage your risk, and stay disciplined.",
                "Subscribe to Trading Edge for regular US and Indian market updates, intraday strategies, weekly analysis, and options education. Thank you for watching. Trade smart and stay disciplined!",
                "Disclaimer: This video is for educational and informational purposes only. It is not financial advice or a recommendation to buy or sell any security or derivative. Trading and options involve substantial risk, including the potential loss of your entire investment. Always do your own research and manage your risk."
            ])
        ]
        title = "US & Indian Stock Market Outlook — Intraday, Weekly & Options"
    else:
        sections = [
            ("SCENE 1 — INTRODUCTION (0:00–0:30)", [
                "అందరికీ నమస్కారం! Trading Edge ఛానల్‌కి స్వాగతం.",
                "స్మార్ట్ ట్రేడింగ్ ఐడియాస్, మార్కెట్ అనాలిసిస్ మరియు మంచి ట్రేడింగ్ నిర్ణయాల కోసం మీ Trading Edge.",
                "ఈరోజు వీడియోలో US స్టాక్ మార్కెట్, ఇండియన్ స్టాక్ మార్కెట్, ముఖ్యమైన Intraday Levels, Weekly Market Outlook మరియు Options Trading Education గురించి తెలుసుకుందాం. ప్రారంభిద్దాం!"
            ]),
            ("SCENE 2 — US MARKET OVERVIEW (0:30–2:00)", [
                "ముందుగా US స్టాక్ మార్కెట్ గురించి తెలుసుకుందాం. మనం S&P 500, Nasdaq మరియు Dow Jones పై దృష్టి పెడదాం.",
                *levels[:3],
                f"ఇప్పుడు మూడు ముఖ్యమైన స్టాక్స్ గురించి మాట్లాడుకుందాం: {stocks}. ప్రతి స్టాక్‌లో Price Action, Trading Volume, Previous Session High మరియు Low, అలాగే ఆ స్టాక్‌కు సంబంధించిన Support మరియు Resistance గమనించండి. ఈ ఎపిసోడ్ కోసం వ్యక్తిగత స్టాక్ ధరలు లేదా లెవల్స్ ఇవ్వలేదు. అందువల్ల ఊహించి ఎలాంటి ధరలను చూపించము.",
                "మార్కెట్ ప్రారంభంలో పైకి వెళ్లిందని అదే దిశలో కొనసాగుతుందని అనుకోకండి. ట్రేడ్ గురించి ఆలోచించే ముందు Price Action మరియు Volume Confirmation కోసం వేచి ఉండండి."
            ]),
            ("SCENE 3 — INDIAN MARKET OVERVIEW (2:00–3:30)", [
                "ఇప్పుడు ఇండియన్ స్టాక్ మార్కెట్ గురించి తెలుసుకుందాం. మన ప్రధాన ఫోకస్ NIFTY 50 మరియు BANK NIFTY.",
                *levels[3:],
                "ఈ లెవల్స్ మార్కెట్‌ను గమనించడానికి ఉపయోగపడే Reference Levels మాత్రమే. ఇవి ఖచ్చితంగా రివర్స్ అయ్యే పాయింట్లు కావు. ట్రేడ్ ఎంట్రీకి ముందు Breakout, Breakdown, Rejection లేదా Consolidation ద్వారా Confirmation కోసం వేచి ఉండండి."
            ]),
            ("SCENE 4 — INTRADAY TRADING STRATEGY (3:30–5:00)", [
                "ఇప్పుడు ఒక సింపుల్ Intraday విధానం గురించి తెలుసుకుందాం. దీని పేరు Breakout and Retest.",
                "Step One: ముఖ్యమైన Support లేదా Resistance Level గుర్తించండి. Step Two: ఆ Level దాటి Candle Close అయ్యే వరకు వేచి ఉండండి. Step Three: ధర తిరిగి అదే Level దగ్గరకు వచ్చి Retest ఇస్తుందా గమనించండి. Step Four: ఎంట్రీకి ముందే Stop-Loss నిర్ణయించండి. Step Five: మీ Risk-Reward Plan ఆధారంగా Target నిర్ణయించండి.",
                "ఉదాహరణకు, మీ Risk 100 Points అయితే, Two-to-One Reward-to-Risk Ratio ప్రకారం Target 200 Points అవుతుంది. ఇది విద్యాపరమైన ఉదాహరణ మాత్రమే; ఏ ఇండెక్స్‌కూ ట్రేడింగ్ సిగ్నల్ కాదు.",
                "ధర ఒక్కసారిగా పెరిగినా లేదా తగ్గినా వెంటనే ట్రేడ్ చేయకండి. ఎక్కువ ట్రేడ్స్ కంటే Discipline మరియు Risk Management ముఖ్యం."
            ]),
            ("SCENE 5 — OPTIONS TRADING EDUCATION (5:00–6:30)", [
                "CALL Option సాధారణంగా Underlying Asset ధర పెరిగినప్పుడు లాభపడే అవకాశం కలిగి ఉంటుంది. PUT Option సాధారణంగా ధర తగ్గినప్పుడు లాభపడే అవకాశం కలిగి ఉంటుంది.",
                "Options ధరలపై Strike Price, Expiry, Implied Volatility మరియు Option Greeks ప్రభావం చూపుతాయి. Open Interest, Volume, Bid-Ask Spread, Liquidity మరియు గరిష్ఠ నష్టం పరిశీలించండి.",
                "Option Buyers విషయంలో మార్కెట్ పెద్దగా కదలకపోయినా Time Decay వల్ల Option Value తగ్గవచ్చు. ధర తక్కువగా ఉందని మాత్రమే Options కొనకండి.",
                "ఈ ఎపిసోడ్‌లో నిర్దిష్ట Option Contract, Strike, Expiry, Entry లేదా Target సూచించడం లేదు."
            ]),
            ("SCENE 6 — WEEKLY MARKET OUTLOOK (6:30–7:30)", [
                "Weekly Outlook కోసం Weekly Highs, Weekly Lows, Moving Averages, Economic Announcements మరియు Earnings Events పరిశీలించండి.",
                "Scenario One: ధర Resistance దాటి దాని పైన కొనసాగితే Bullish Momentum Confirmation కోసం గమనించండి. Scenario Two: ధర Support కిందకు వెళ్లి అక్కడే కొనసాగితే Bearish Continuation గమనించండి.",
                "ఈ రెండు పరిస్థితుల్లో ఏదీ కనిపించకపోతే ట్రేడ్ చేయకుండా ఉండటం కూడా మంచి నిర్ణయమే."
            ]),
            ("SCENE 7 — CLOSING AND DISCLAIMER (7:30–8:00)", [
                "ఈరోజు Trading Edge Market Outlook ఇంతటితో ముగుస్తుంది. Market Analyze చేయండి, Trade Plan చేయండి, Risk Manage చేయండి మరియు Discipline పాటించండి.",
                "US మరియు Indian Market Updates, Intraday Strategies, Weekly Analysis మరియు Options Education కోసం Trading Edge ఛానల్‌ను Subscribe చేయండి. చూసినందుకు ధన్యవాదాలు. తెలివిగా ట్రేడ్ చేయండి. క్రమశిక్షణతో ముందుకు సాగండి!",
                "Disclaimer: ఈ వీడియో కేవలం విద్యా మరియు సమాచార ప్రయోజనాల కోసం మాత్రమే. ఇది ఆర్థిక సలహా కాదు లేదా ఏదైనా సెక్యూరిటీ లేదా డెరివేటివ్ కొనండి, అమ్మండి అనే సిఫార్సు కాదు. ట్రేడింగ్ మరియు Options‌లో గణనీయమైన నష్టాలు వచ్చే అవకాశం ఉంది. మీ స్వంత పరిశోధన చేయండి మరియు రిస్క్‌ను జాగ్రత్తగా నిర్వహించండి."
            ])
        ]
        title = "US మరియు ఇండియన్ స్టాక్ మార్కెట్ అవుట్‌లుక్ — Intraday, Weekly & Options"

    header = [
        "# TRADING EDGE — EPISODE 01",
        f"## {title}",
        f"**Recording date:** {date}",
        f"**Market data:** User-supplied values; verify before publication.",
        ""
    ]
    body = []
    for heading, paragraphs in sections:
        body.append(f"## {heading}")
        body.extend(paragraphs)
        body.append("")
    return "\n\n".join(header + body).strip() + "\n"


def create_assets(data: dict, output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    files = []
    storyboard = [
        ("Introduction", "Presenter left; Trading Edge title and animated market background right."),
        ("US market", "Show S&P 500 and Nasdaq level cards. Show Dow Jones values only as unverified reference levels with a visible instrument-verification note. Show NVIDIA, Apple, Tesla name cards; do not invent their prices."),
        ("Indian market", "Show NIFTY 50 and BANK NIFTY support/resistance cards using supplied values."),
        ("Intraday strategy", "Illustrate breakout, close beyond level, retest, confirmation, stop-loss and risk/reward. Use a clearly labeled educational diagram, not a live signal."),
        ("Options education", "Show CALL/PUT concepts and an options-chain illustration. Do not show a specific contract or strike."),
        ("Weekly outlook", "Show generic weekly chart and two conditional scenarios; no directional prediction."),
        ("Closing", "Presenter and Trading Edge branding; display educational disclaimer.")
    ]
    for lang in ("en", "te"):
        script_path = output_dir / f"trading_edge_episode_01_{lang}_script.md"
        script_path.write_text(build_script(data, lang), encoding="utf-8")
        files.append(script_path)

        # Narration text preserves paragraphs but excludes Markdown headings and metadata.
        narration_lines = []
        for line in script_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("**"):
                continue
            narration_lines.append(stripped)
        narration_path = output_dir / f"trading_edge_episode_01_{lang}_narration.txt"
        narration_path.write_text("\n".join(narration_lines) + "\n", encoding="utf-8")
        files.append(narration_path)

        scene_list = []
        for idx, (heading, visual) in enumerate(storyboard, start=1):
            scene_list.append({
                "scene_number": idx,
                "heading": heading,
                "visual_direction": visual,
                "presenter_position": "left",
                "charts_position": "right"
            })
        storyboard_path = output_dir / f"trading_edge_episode_01_{lang}_storyboard.json"
        storyboard_path.write_text(json.dumps({
            "episode": "Trading Edge Episode 1",
            "language": lang,
            "recording_date": data["recording_date"],
            "aspect_ratio": "16:9",
            "resolution": "1920x1080",
            "presenter_layout": "left",
            "charts_layout": "right",
            "manual_review_required": True,
            "rendered_video": False,
            "scenes": scene_list
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        files.append(storyboard_path)

    metadata = {
        "episode": "Trading Edge Episode 1",
        "recording_date": data["recording_date"],
        "title_en": "US & Indian Stock Market Outlook | Intraday, Weekly & Options",
        "title_te": "US మరియు ఇండియన్ స్టాక్ మార్కెట్ అవుట్‌లుక్ | Intraday, Weekly & Options",
        "stocks_covered": data["stocks_to_cover"],
        "market_inputs_file": "episode_01_market_inputs.json",
        "dow_jones_verification_required": True,
        "review_required": True,
        "publish_automatically": False,
        "description_en": "Educational market overview using supplied reference levels. Verify all values, especially the Dow Jones instrument and units, before publication. Not financial advice.",
        "description_te": "ఇచ్చిన మార్కెట్ లెవల్స్ ఆధారంగా రూపొందించిన విద్యాపరమైన మార్కెట్ అవలోకనం. ప్రచురించే ముందు అన్ని విలువలను, ముఖ్యంగా Dow Jones Instrument మరియు Units‌ను నిర్ధారించండి. ఇది ఆర్థిక సలహా కాదు."
    }
    metadata_path = output_dir / "trading_edge_episode_01_youtube_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    files.append(metadata_path)
    return files


def main():
    parser = argparse.ArgumentParser(description="Generate Trading Edge Episode 1 English and Telugu production files.")
    parser.add_argument("--inputs", type=Path, default=DEFAULT_INPUTS, help="JSON file containing manually supplied market levels.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output directory.")
    args = parser.parse_args()
    data = load_inputs(args.inputs)
    generated = create_assets(data, args.output)
    print("Trading Edge Episode 1 assets created:")
    for path in generated:
        print(f"  {path}")
    print("Note: Audio/video rendering is not performed by this command. Review the scripts and verify market data before recording.")


if __name__ == "__main__":
    main()
