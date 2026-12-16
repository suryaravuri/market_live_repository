
import json
import time
import logging
import subprocess
from pathlib import Path
from datetime import datetime, timezone

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]

ANCHOR = ROOT / "assets/presenter/anchor.png"

SUMMARY_DIR = ROOT / "data/live/summaries"

AUDIO_MANIFEST = (
    ROOT / "data/live/audio/latest_audio.json"
)

VIDEO_DIR = ROOT / "data/live/video"

WIDTH = 1920
HEIGHT = 1080
FPS = 30

POLL_INTERVAL = 5
MAX_AGE = 360

BACKGROUND = "#080F1C"
PANEL = "#111C2E"
WHITE = "#F1F5F9"
GREEN = "#00D4AA"
RED = "#FF5263"
MUTED = "#94A3B8"

LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            LOG_DIR / "video_compositor.log",
            encoding="utf-8"
        ),
        logging.StreamHandler()
    ],
    force=True
)

logger = logging.getLogger("TradingEdge.Video")


def font(size, bold=False):
    name = "arialbd.ttf" if bold else "arial.ttf"

    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default(size=size)


def load_matching_summary(summary_id):
    timestamp = datetime.fromisoformat(
        summary_id.replace("Z", "+00:00")
    )

    date = timestamp.astimezone(
        timezone.utc
    ).strftime("%Y%m%d")

    latest = SUMMARY_DIR / "us_market_latest.json"

    if latest.exists():
        summary = json.loads(
            latest.read_text(encoding="utf-8")
        )

        if summary["generated_at"] == summary_id:
            return summary

    archive = SUMMARY_DIR / f"us_summary_{date}.jsonl"

    if archive.exists():
        with archive.open("r", encoding="utf-8") as file:
            for line in file:
                try:
                    summary = json.loads(line)

                    if summary["generated_at"] == summary_id:
                        return summary

                except json.JSONDecodeError:
                    continue

    raise ValueError("Matching market summary not found")


def trend_color(trend):
    if trend == "BULLISH":
        return GREEN

    if trend == "BEARISH":
        return RED

    return MUTED


def create_market_frame(summary, language, output):
    canvas = Image.new(
        "RGB", (WIDTH, HEIGHT), BACKGROUND
    )

    draw = ImageDraw.Draw(canvas)

    # Channel header
    draw.rectangle(
        (0, 0, WIDTH, 115),
        fill=PANEL
    )

    draw.text(
        (45, 25),
        "TRADING EDGE",
        font=font(54, True),
        fill=GREEN
    )

    draw.text(
        (1280, 25),
        f"US MARKET | {language.upper()}",
        font=font(30, True),
        fill=WHITE
    )

    draw.text(
        (1280, 67),
        "MARKET SNAPSHOT",
        font=font(25),
        fill=MUTED
    )

    # Presenter image
    with Image.open(ANCHOR) as image:
        presenter = ImageOps.fit(
            image.convert("RGB"),
            (800, 760),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.35)
        )

    canvas.paste(presenter, (35, 135))

    # Presenter lower third
    draw.rectangle(
        (35, 805, 835, 895),
        fill="#142D4C"
    )

    draw.text(
        (60, 817),
        "TRADING EDGE",
        font=font(32, True),
        fill=WHITE
    )

    draw.text(
        (60, 855),
        "AI Financial News Presenter",
        font=font(24),
        fill=MUTED
    )

    # Market panel
    draw.rounded_rectangle(
        (860, 135, 1885, 895),
        radius=20,
        fill=PANEL
    )

    draw.text(
        (895, 155),
        "US MARKET WATCHLIST",
        font=font(38, True),
        fill=WHITE
    )

    sentiment = summary["sentiment"]

    draw.text(
        (895, 215),
        f"Sentiment: {sentiment}",
        font=font(30, True),
        fill=trend_color(sentiment)
    )

    counts = (
        f"Bullish: {summary['bullish']}   "
        f"Bearish: {summary['bearish']}   "
        f"Sideways: {summary['sideways']}"
    )

    draw.text(
        (895, 265),
        counts,
        font=font(27),
        fill=MUTED
    )

    # Table headings
    y = 330

    for x, title in [
        (895, "SYMBOL"),
        (1120, "PRICE"),
        (1370, "TREND"),
        (1690, "RSI")
    ]:
        draw.text(
            (x, y),
            title,
            font=font(25, True),
            fill=MUTED
        )

    y = 390

    for stock in summary["stocks"]:
        trend = stock.get("trend") or "UNKNOWN"

        price = stock.get("price")
        rsi = stock.get("rsi")

        price_text = (
            f"${price:,.2f}"
            if price is not None else "N/A"
        )

        rsi_text = (
            f"{rsi:.2f}"
            if rsi is not None else "N/A"
        )

        draw.text(
            (895, y),
            stock["symbol"],
            font=font(34, True),
            fill=WHITE
        )

        draw.text(
            (1120, y),
            price_text,
            font=font(32),
            fill=WHITE
        )

        draw.text(
            (1370, y),
            trend,
            font=font(28, True),
            fill=trend_color(trend)
        )

        draw.text(
            (1690, y),
            rsi_text,
            font=font(30),
            fill=WHITE
        )

        draw.line(
            (895, y + 52, 1850, y + 52),
            fill="#263449",
            width=2
        )

        y += 75

    if not summary["stocks"]:
        draw.text(
            (895, 420),
            "Recent market data unavailable",
            font=font(30),
            fill=MUTED
        )

    # Alert bar
    draw.rectangle(
        (0, 920, WIDTH, 995),
        fill="#173453"
    )

    alert_text = "No configured alerts in this snapshot"

    if summary["alerts"]:
        alert = summary["alerts"][0]

        signal = alert["signal"].replace("_", " ")

        alert_text = (
            f"{alert['symbol']} | {signal}"
        )

    draw.text(
        (45, 939),
        f"MARKET UPDATE: {alert_text}",
        font=font(32, True),
        fill=WHITE
    )

    # Footer
    timestamp = datetime.fromisoformat(
        summary["generated_at"].replace(
            "Z", "+00:00"
        )
    )

    footer = (
        f"Snapshot: {timestamp:%Y-%m-%d %H:%M:%S} UTC"
        " | Alpaca IEX"
        " | Educational analysis"
    )

    draw.text(
        (45, 1020),
        footer,
        font=font(25),
        fill=MUTED
    )

    canvas.save(output)

    logger.info("Market frame created: %s", output)


def generate_video(language, audio, summary):
    directory = VIDEO_DIR / language
    directory.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.fromisoformat(
        summary["generated_at"].replace(
            "Z", "+00:00"
        )
    )

    stamp = timestamp.strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    frame = directory / f"us_{stamp}.png"

    output = directory / f"us_{stamp}.mp4"

    temporary = directory / f"us_{stamp}.tmp.mp4"

    if output.exists():
        return output

    if not Path(audio).is_file():
        raise FileNotFoundError(audio)

    create_market_frame(
        summary, language, frame
    )

    command = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel", "error",

        "-loop", "1",
        "-framerate", str(FPS),
        "-i", str(frame),

        "-i", str(audio),

        "-vf", "format=nv12",
        "-c:v", "h264_qsv",
        "-preset", "veryfast",
        "-global_quality", "23",

        "-c:a", "aac",
        "-b:a", "192k",


        "-movflags", "+faststart",

        "-shortest",

        str(temporary)
    ]

    logger.info(
        "Rendering %s video...", language
    )

    subprocess.run(command, check=True)

    temporary.replace(output)

    logger.info(
        "%s video generated: %s",
        language, output
    )

    return output


def main():
    last_processed = None
    last_heartbeat = 0

    VIDEO_DIR.mkdir(
        parents=True, exist_ok=True
    )

    if not ANCHOR.exists():
        raise FileNotFoundError(ANCHOR)

    logger.info(
        "Trading Edge Video Compositor started"
    )

    while True:

        if time.monotonic() - last_heartbeat >= 30:
           logger.info(
              "Heartbeat | Video compositor running | "
              "Waiting for new audio manifest"
           )
           last_heartbeat = time.monotonic()

        try:
            if AUDIO_MANIFEST.exists():
                audio = json.loads(
                    AUDIO_MANIFEST.read_text(
                        encoding="utf-8"
                    )
                )

                summary_id = audio["summary_id"]

                timestamp = datetime.fromisoformat(
                    summary_id.replace(
                        "Z", "+00:00"
                    )
                )

                age = (
                    datetime.now(timezone.utc)
                    - timestamp
                ).total_seconds()

                if (
                    summary_id != last_processed
                    and 0 <= age <= MAX_AGE
                ):
                    summary = load_matching_summary(
                        summary_id
                    )

                    english = generate_video(
                        "english",
                        audio["english"],
                        summary
                    )

                    telugu = generate_video(
                        "telugu",
                        audio["telugu"],
                        summary
                    )

                    manifest = {
                        "summary_id": summary_id,
                        "english": str(english),
                        "telugu": str(telugu)
                    }

                    latest = (
                        VIDEO_DIR / "latest_video.json"
                    )

                    temp = latest.with_suffix(".tmp")

                    temp.write_text(
                        json.dumps(
                            manifest, indent=2
                        ),
                        encoding="utf-8"
                    )

                    temp.replace(latest)

                    last_processed = summary_id

                    logger.info(
                        "Both language videos ready"
                    )

        except Exception as exc:
            logger.error(
                "Video compositor error: %s", exc
            )

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Video compositor stopped")
