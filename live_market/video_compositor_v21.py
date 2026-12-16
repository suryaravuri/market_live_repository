
import json
import os
import threading
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
import sqlite3
import tempfile
import math
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator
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

VIDEO_DIR = ROOT / "data/live/video_v21"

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
        RotatingFileHandler(
            LOG_DIR / "video_compositor_v21.log",
            encoding="utf-8", maxBytes=5_000_000, backupCount=3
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


def duration_seconds(audio):
    result = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(audio)
    ], text=True, timeout=30)
    duration = float(result.strip())
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Invalid audio duration")
    return duration


ALIASES = {
    "SPY": ("S&P 500 ETF", "ఎస్ పీ వై"),
    "QQQ": ("Nasdaq-100 ETF", "క్యూ క్యూ క్యూ"),
    "DIA": ("Dow Jones ETF", "డౌ జోన్స్", "డి ఐ ఏ", "డీ ఐ ఏ"),
    "NVDA": ("NVIDIA", "ఎన్విడియా"),
    "AAPL": ("Apple", "ఆపిల్"),
    "TSLA": ("Tesla", "టెస్లా"),
}


def scene_plan(summary, language, duration, commentary_path=None):
    path = Path(commentary_path) if commentary_path else snapshot_path(summary["generated_at"])
    if not path.exists():
        path = ROOT / "data/live/commentary/us_commentary_latest.json"
    try:
        commentary = json.loads(path.read_text(encoding="utf-8"))
        if commentary["summary_id"] != summary["generated_at"]:
            raise ValueError("Commentary snapshot mismatch")
        paragraphs = [x.strip() for x in commentary[language].split("\n\n") if x.strip()]
        if not paragraphs:
            raise ValueError("Empty commentary")
    except (OSError, ValueError, KeyError) as exc:
        logger.warning("Overview only: %s", exc)
        return [(None, duration)]
    stocks = {s["symbol"]: s for s in summary["stocks"]}
    weights = [max(1, len(x.split())) for x in paragraphs]
    scenes = []
    for paragraph, weight in zip(paragraphs, weights):
        symbol = next((s for s in stocks if any(paragraph.casefold().startswith(alias.casefold()) for alias in ALIASES.get(s, (s,)))), None)
        # Only paragraphs containing the candle analysis get a chart.
        if "RSI" not in paragraph and "ఆర్ ఎస్ ఐ" not in paragraph:
            symbol = None
        seconds = duration * weight / sum(weights)
        if scenes and scenes[-1][0] == symbol:
            scenes[-1] = (symbol, scenes[-1][1] + seconds)
        else:
            scenes.append((symbol, seconds))
    return scenes


def chart_frame(base, stock, output):
    symbol = stock["symbol"]
    cutoff = pd.Timestamp(stock["timestamp"])
    db = ROOT / "data/live/candles/candles.db"
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=10) as conn:
        df = pd.read_sql_query(
            "SELECT timestamp, open, high, low, close, volume FROM candles "
            "WHERE symbol=? AND feed='iex' AND timestamp<=? ORDER BY timestamp DESC LIMIT 300",
            conn, params=(symbol, cutoff.isoformat()))
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df = df.sort_values("timestamp").reset_index(drop=True)
    if df.empty or df.iloc[-1]["timestamp"] != cutoff or not math.isclose(float(df.iloc[-1]["close"]), float(stock["price"]), abs_tol=0.005):
        raise ValueError(f"{symbol}: matching candle unavailable")
    for n in (20, 50):
        df[f"ema{n}"] = df.close.ewm(span=n, adjust=False, min_periods=n).mean()
    df = df.tail(60).reset_index(drop=True)
    fig, (ax, vol) = plt.subplots(2, 1, figsize=(10, 5.6), dpi=100, sharex=True, gridspec_kw={"height_ratios": [3, 1]}, facecolor=PANEL)
    try:
        for axis in (ax, vol):
            axis.set_facecolor(PANEL)
            axis.tick_params(colors=MUTED, labelsize=10)
            axis.grid(alpha=.15)
            for spine in axis.spines.values():
                spine.set_color(MUTED)
        for i, row in df.iterrows():
            color = GREEN if row.close >= row.open else RED
            ax.vlines(i, row.low, row.high, color=color)
            ax.add_patch(Rectangle((i-.32, min(row.open,row.close)), .64, max(abs(row.close-row.open), .001), color=color))
            vol.bar(i, row.volume, color=color, width=.64)
        ax.plot(df.ema20, color="#FBBF24", label="EMA20")
        ax.plot(df.ema50, color="#60A5FA", label="EMA50")
        for key, color in (("support", GREEN), ("resistance", RED)):
            if stock.get(key) is not None:
                ax.axhline(stock[key], color=color, linestyle="--", label=key.title())
        ax.legend(loc="best", fontsize=9, labelcolor=WHITE, facecolor=PANEL)
        ax.set_xlim(-1, len(df))
        ax.yaxis.set_major_locator(MaxNLocator(5))
        vol.set_ylabel("Volume", color=MUTED)
        ticks = list(range(0, len(df), max(1, len(df)//6)))
        vol.set_xticks(ticks, [df.timestamp.iloc[i].tz_convert("America/New_York").strftime("%H:%M") for i in ticks])
        fig.subplots_adjust(left=.09, right=.97, top=.96, bottom=.10, hspace=.08)
        fig.canvas.draw()
        chart = Image.frombuffer("RGBA", fig.canvas.get_width_height(), fig.canvas.buffer_rgba(), "raw", "RGBA", 0, 1).convert("RGB")
    finally:
        plt.close(fig)
    with Image.open(base) as img:
        canvas = img.convert("RGB")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((860,135,1885,895), fill=PANEL)
    draw.text((890,155), f"{symbol} | ${stock['price']:.2f} | {stock['trend']}", font=font(36,True), fill=trend_color(stock['trend']))
    draw.text((890,210), f"1-minute IEX candles | {cutoff:%H:%M} UTC | RSI {stock.get('rsi')}", font=font(24), fill=MUTED)
    canvas.paste(chart.resize((1000,560)), (870,260))
    draw.text((890,840), "Historical snapshot | Times on chart: ET", font=font(24), fill=MUTED)
    canvas.save(output)


def generate_video(language, audio, summary, commentary_path=None, cache=None):
    cache = {} if cache is None else cache
    directory = VIDEO_DIR / language
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.fromisoformat(summary["generated_at"].replace("Z", "+00:00")).strftime("%Y%m%d_%H%M%S_%f")
    output = directory / f"us_{stamp}.mp4"
    if output.exists():
        return output
    audio = Path(audio).resolve()
    duration = duration_seconds(audio)
    scenes = scene_plan(summary, language, duration, commentary_path)
    stocks = {s["symbol"]: s for s in summary["stocks"]}
    with tempfile.TemporaryDirectory(prefix="render_", dir=directory) as folder:
        work = Path(folder)
        base = work / "overview.png"
        create_market_frame(summary, language, base)
        # Bake ticker text into a wide image, avoiding platform-specific drawtext font paths.
        ticker = "    |    ".join(f"{s['symbol']}  ${s['price']:.2f}  {s['trend']}" for s in stocks.values() if s.get('price') is not None) or "Market data unavailable"
        f = font(30, True)
        tw = max(1920, int(f.getlength(ticker)) + 120)
        strip = Image.new("RGB", (tw*2, 75), "#173453")
        d = ImageDraw.Draw(strip)
        for x in (20, tw+20):
            d.text((x,18), ticker, font=f, fill=WHITE)
        strip.save(work / "ticker.png")
        lines = []
        for i, (symbol, seconds) in enumerate(scenes):
            frame = base
            if symbol:
                try:
                    frame = work / f"{symbol}.png"
                    if symbol not in cache:
                        chart_frame(base, stocks[symbol], frame)
                        with Image.open(frame) as im:
                            cache[symbol] = im.crop((860,135,1886,896)).copy()
                    else:
                        with Image.open(base) as im:
                            canvas = im.convert("RGB")
                        canvas.paste(cache[symbol], (860,135))
                        canvas.save(frame)
                except Exception as exc:
                    logger.warning("Chart fallback %s: %s", symbol, exc)
                    frame = base
            lines.extend([f"file '{frame.name}'", f"duration {seconds:.6f}"])
        lines.append(f"file '{frame.name}'")
        (work / "scenes.txt").write_text("\n".join(lines)+"\n", encoding="utf-8")
        filters = f"[0:v]fps={FPS},format=yuv420p[base];[1:v]crop=1920:75:x='mod(t*120,{tw})':y=0[ticker];[base][ticker]overlay=0:920,format=nv12[v]"
        common = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-filter_complex_threads", "2", "-f", "concat", "-safe", "1", "-i", "scenes.txt", "-loop", "1", "-framerate", str(FPS), "-i", "ticker.png", "-i", str(audio), "-filter_complex", filters, "-map", "[v]", "-map", "2:a:0", "-t", str(duration), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
        for encoder in (["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "23"], ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-crf", "23", "-pix_fmt", "yuv420p"]):
            try:
                logger.info("Rendering %s | %s | %d scenes", language, encoder[1], len(scenes))
                run_encoder(common + encoder + ["result.mp4"], work, language, duration)
                (work / "result.mp4").replace(output)
                break
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                if encoder[1] == "libx264":
                    raise
                logger.warning("Quick Sync failed; retrying CPU encoder")
    logger.info("%s video generated: %s", language, output)
    return output


def snapshot_path(summary_id):
    stamp = datetime.fromisoformat(summary_id.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    return ROOT / "data/live/commentary/archive" / f"us_{stamp}.json"


def atomic_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


@contextmanager
def instance_lock():
    # Keep the lock file; the OS releases the byte lock on process exit.
    path = ROOT / "logs/video_compositor_v21.lock"
    with path.open("a+b") as handle:
        if path.stat().st_size == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            logger.error("Another V2.1 compositor holds the lock")
            raise SystemExit(1)
        yield


def run_encoder(command, work, language, duration):
    started = time.monotonic()
    timeout = float(os.environ.get("TRADING_EDGE_RENDER_TIMEOUT", "240"))
    command = command[:1] + ["-nostdin", "-progress", "pipe:1", "-stats_period", "10"] + command[1:]
    with subprocess.Popen(command, cwd=work, stdout=subprocess.PIPE, text=True) as proc:
        def report():
            for line in proc.stdout:
                if line.startswith("out_time_us="):
                    try:
                        seconds = int(line.split("=", 1)[1]) / 1_000_000
                        logger.info("%s progress %.1f%% | elapsed %.1fs", language, min(100, 100*seconds/duration), time.monotonic()-started)
                    except ValueError:
                        pass
        reader = threading.Thread(target=report, daemon=True)
        reader.start()
        try:
            code = proc.wait(timeout=timeout)
            if code:
                raise subprocess.CalledProcessError(code, command)
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        finally:
            reader.join(timeout=5)
    logger.info("%s render completed in %.2fs", language, time.monotonic()-started)


def main():
    with instance_lock():
        run_loop()


def run_loop():
    last_processed = None
    latest = VIDEO_DIR / "latest_video.json"
    if latest.exists():
        try:
            previous = json.loads(latest.read_text(encoding="utf-8"))
            if all(Path(previous[k]).is_file() for k in ("english", "telugu")):
                last_processed = previous["summary_id"]
        except (OSError, ValueError, KeyError):
            logger.warning("Cannot restore checkpoint")
    last_heartbeat = 0

    VIDEO_DIR.mkdir(
        parents=True, exist_ok=True
    )

    if not ANCHOR.exists():
        raise FileNotFoundError(ANCHOR)

    logger.info(
        "Trading Edge Video Compositor V2.1 started"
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

                    cache = {}
                    commentary_path = audio.get("commentary_path")
                    english = generate_video(
                        "english",
                        audio["english"],
                        summary, commentary_path, cache
                    )

                    telugu = generate_video(
                        "telugu",
                        audio["telugu"],
                        summary, commentary_path, cache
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
