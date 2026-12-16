"""Render chart-led StockScanner MP4 drafts.

The renderer is deliberately isolated from scanner calculations. It reads the
already-produced OHLC/indicator/zone CSVs and only changes presentation.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import json
import os
import re
import subprocess

from dotenv import load_dotenv
load_dotenv()

DEFAULT_SETTINGS = {
    "chart_timeframe": "1d",
    "lookback_bars": 90,
    "show_candlesticks": True,
    "show_support_resistance": True,
    "show_zone_labels": False,
    "max_zones_per_type": 3,
    "show_ema20": True,
    "show_ema50": True,
    "show_sma200": True,
    "show_volume": True,
    "show_rsi": True,
    "show_macd": True,
    "show_adx": True,
    "show_rvol": True,
    "show_timeframe_trend": True,
    "show_bull_bear_scores": True,
    "width": 16,
    "height": 9,
    "dpi": 140
}


def load_chart_settings(settings_path: Path | None = None, timeframe: str | None = None) -> dict:
    """Load optional JSON presentation settings; missing keys use safe defaults."""
    settings = dict(DEFAULT_SETTINGS)
    path = Path(settings_path) if settings_path else Path(__file__).with_name("chart_settings.json")
    if path.exists():
        supplied = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(supplied, dict):
            raise ValueError(f"Chart settings must be a JSON object: {path}")
        settings.update(supplied)
    if timeframe:
        settings["chart_timeframe"] = timeframe
    allowed = {"5m", "15m", "30m", "1h", "1d", "1w"}
    if settings["chart_timeframe"] not in allowed:
        raise ValueError(f"Unsupported chart_timeframe {settings['chart_timeframe']!r}; use one of {sorted(allowed)}")
    settings["lookback_bars"] = max(20, min(int(settings["lookback_bars"]), 500))
    return settings


def create_storyboard(script_path: Path) -> Path:
    script_path = Path(script_path)
    lines = script_path.read_text(encoding="utf-8").splitlines()
    scenes = []
    current = {"heading": "Opening", "narration": []}
    for line in lines:
        if line.startswith("## ") or line.startswith("# "):
            if current["narration"] or not scenes:
                scenes.append(current)
            current = {"heading": line.lstrip("# ").strip(), "narration": []}
        elif line.strip():
            current["narration"].append(re.sub(r"[*`]", "", line.strip()))
    if current["narration"] or not scenes:
        scenes.append(current)
    manifest = {
        "source_script": script_path.name,
        "rendered_video": False,
        "manual_review_required": True,
        "scenes": [
            {
                "scene_number": i + 1,
                "heading": scene["heading"],
                "narration": " ".join(scene["narration"]),
                "visual_direction": "Candlestick price chart, support/resistance zones, technical indicator bar panels, source date/hour and risk disclaimer."
            }
            for i, scene in enumerate(scenes)
        ]
    }
    out = script_path.with_name(script_path.stem.replace("_script", "_storyboard") + ".json")
    out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def _read_csv(path):
    import pandas as pd
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path)
    if "timestamp" in frame.columns:
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], errors="coerce", utc=True)
        frame = frame.dropna(subset=["timestamp"]).sort_values("timestamp")
    return frame


def _zone_file(project_dir: Path, symbol: str, timeframe: str):
    validated = project_dir / "data" / "support_resistance" / "zones" / f"{symbol}_{timeframe}_zones.csv"
    structural = project_dir / "data" / "production_structure" / "zones" / f"{symbol}_{timeframe}_zones.csv"
    if validated.exists():
        return validated
    if structural.exists():
        return structural
    return None


def _make_visual(script_path: Path, image_path: Path, chart_settings_path: Path | None = None,
                 timeframe: str | None = None) -> Path:
    """Create a chart-led 16:9 visual from existing CSV outputs only."""
    import numpy as np
    import pandas as pd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from matplotlib.ticker import MaxNLocator, FuncFormatter

    settings = load_chart_settings(chart_settings_path, timeframe)
    project_dir = Path(__file__).resolve().parents[1]
    symbol = script_path.name.split("_")[0].upper()
    tf = settings["chart_timeframe"]
    indicators_path = project_dir / "data" / "indicators" / f"{symbol}_{tf}_indicators.csv"
    candles_path = project_dir / "stocks_data" / f"{symbol}_{tf}.csv"
    data = _read_csv(indicators_path)
    if data.empty:
        data = _read_csv(candles_path)
    if data.empty:
        raise FileNotFoundError(f"No candle/indicator data found for {symbol} {tf}: {indicators_path} or {candles_path}")

    data = data.tail(settings["lookback_bars"]).copy().reset_index(drop=True)
    required = {"open", "high", "low", "close"}
    if not required.issubset(data.columns):
        raise ValueError(f"{symbol} {tf} data is missing OHLC columns: {sorted(required - set(data.columns))}")
    for col in required | {"volume", "EMA_20", "EMA_50", "SMA_200", "RSI_14", "MACD_HISTOGRAM",
                           "ADX_14", "PLUS_DI_14", "MINUS_DI_14", "RVOL_20",
                           "BULLISH_SCORE", "BEARISH_SCORE"}:
        if col in data.columns:
            data[col] = pd.to_numeric(data[col], errors="coerce")

    dates = data["timestamp"].astype("int64").to_numpy() / 86_400_000_000_000
    x = np.arange(len(data))
    if len(dates) > 1:
        spacing = float(np.median(np.diff(dates)))
        candle_width = max(0.12, min(0.72, spacing * 0.68))
    else:
        candle_width = 0.6

    plt.rcParams.update({
        "figure.facecolor": "#101827", "axes.facecolor": "#172235",
        "axes.edgecolor": "#52657d", "axes.labelcolor": "#dce6f2",
        "xtick.color": "#c8d4e2", "ytick.color": "#c8d4e2",
        "text.color": "#f4f7fb", "grid.color": "#52657d",
        "font.size": 8
    })

    panel_specs = [
        ("price", True),
        ("volume", bool(settings["show_volume"])),
        ("rsi", bool(settings["show_rsi"])),
        ("macd", bool(settings["show_macd"])),
        ("adx", bool(settings["show_adx"])),
        ("rvol", bool(settings["show_rvol"])),
    ]
    active_panels = [name for name, enabled in panel_specs if enabled]
    if not active_panels:
        active_panels = ["price"]
    heights = [4.7 if p == "price" else (1.05 if p == "volume" else 1.2) for p in active_panels]
    fig, axes_arr = plt.subplots(
        len(active_panels), 1, figsize=(settings["width"], settings["height"]),
        sharex=True, gridspec_kw={"height_ratios": heights}
    )
    axes = {name: ax for name, ax in zip(active_panels, np.atleast_1d(axes_arr))}
    fig.subplots_adjust(left=0.065, right=0.985, top=0.88, bottom=0.18, hspace=0.12)

    latest = data.iloc[-1]
    last_stamp = latest["timestamp"].strftime("%b %d, %Y %I %p UTC")
    fig.suptitle(
        f"{symbol}  |  {tf.upper()} CANDLESTICK ANALYSIS  |  {last_stamp}",
        fontsize=15, fontweight="bold", color="#f4f7fb", y=0.965
    )

    ax = axes["price"]
    if settings["show_candlesticks"]:
        for i, row in data.iterrows():
            vals = [row.get(k, np.nan) for k in ("open", "high", "low", "close")]
            if not all(pd.notna(v) for v in vals):
                continue
            op, hi, lo, cl = map(float, vals)
            rising = cl >= op
            candle_color = "#2ecc91" if rising else "#f05b67"
            ax.vlines(x[i], lo, hi, color=candle_color, linewidth=1.0, zorder=3)
            body_low = min(op, cl)
            body_height = max(abs(cl - op), max(abs(cl) * 0.00015, 0.0001))
            ax.add_patch(Rectangle((x[i] - candle_width / 2, body_low), candle_width, body_height,
                                   facecolor=candle_color, edgecolor=candle_color, linewidth=0.5, zorder=4))
    else:
        ax.plot(x, data["close"], color="#55b8ff", linewidth=1.7, label="Close")

    for col, enabled, color, label in [
        ("EMA_20", settings["show_ema20"], "#ffd166", "EMA 20"),
        ("EMA_50", settings["show_ema50"], "#4dabf7", "EMA 50"),
        ("SMA_200", settings["show_sma200"], "#c792ea", "SMA 200"),
    ]:
        if enabled and col in data.columns and data[col].notna().any():
            ax.plot(x, data[col], color=color, linewidth=1.25, label=label, zorder=5)

    if settings["show_support_resistance"]:
        zpath = _zone_file(project_dir, symbol, tf)
        if zpath:
            zones = pd.read_csv(zpath)
            low_price = float(data["low"].min())
            high_price = float(data["high"].max())
            if {"ZONE_LOWER", "ZONE_UPPER", "ZONE_TYPE"}.issubset(zones.columns):
                # Keep the chart readable by showing only the nearest zones of
                # each type to the latest close. Source zone files are untouched.
                zones = zones.copy()
                zones["ZONE_LOWER"] = pd.to_numeric(zones["ZONE_LOWER"], errors="coerce")
                zones["ZONE_UPPER"] = pd.to_numeric(zones["ZONE_UPPER"], errors="coerce")
                zones = zones.dropna(subset=["ZONE_LOWER", "ZONE_UPPER"])
                zones = zones[(zones["ZONE_UPPER"] >= low_price) & (zones["ZONE_LOWER"] <= high_price)]
                last_close = float(latest["close"])
                zones["_distance"] = zones.apply(
                    lambda z: 0.0 if z["ZONE_LOWER"] <= last_close <= z["ZONE_UPPER"]
                    else min(abs(last_close - z["ZONE_LOWER"]), abs(last_close - z["ZONE_UPPER"])),
                    axis=1
                )
                max_zones = max(1, int(settings.get("max_zones_per_type", 3)))
                selected = []
                for kind_name in ("SUPPORT", "RESISTANCE"):
                    subset = zones[zones["ZONE_TYPE"].astype(str).str.upper().str.contains(kind_name)]
                    selected.extend(subset.nsmallest(max_zones, "_distance").to_dict("records"))
                for zone in selected:
                    lower, upper = float(zone["ZONE_LOWER"]), float(zone["ZONE_UPPER"])
                    kind = str(zone["ZONE_TYPE"]).upper()
                    zone_color = "#2ecc91" if "SUPPORT" in kind else "#f05b67"
                    evidence = str(zone.get("EVIDENCE_STATUS", ""))
                    alpha = 0.13 if "STRUCTURAL_ONLY" in evidence else 0.24
                    ax.axhspan(lower, upper, color=zone_color, alpha=alpha, zorder=1)
                    if settings["show_zone_labels"]:
                        status = "structural-only" if "STRUCTURAL_ONLY" in evidence else "zone"
                        ax.text(len(data) - 1, (lower + upper) / 2,
                                f" {kind.title()} {lower:.2f}-{upper:.2f} ({status})",
                                fontsize=6, color=zone_color, va="center", ha="right")
    ax.set_ylabel("Price ($)")
    ax.grid(True, alpha=0.22)
    ax.legend(loc="upper left", ncol=4, fontsize=7, framealpha=0.35)
    ax.set_xlim(-1, len(data))

    if "volume" in axes:
        va = axes["volume"]
        if "volume" in data.columns:
            colors = ["#2ecc91" if c >= o else "#f05b67" for o, c in zip(data["open"], data["close"])]
            va.bar(x, data["volume"].fillna(0), color=colors, width=0.72, alpha=0.8)
        va.set_ylabel("Volume")
        va.grid(True, axis="y", alpha=0.2)
        va.yaxis.set_major_locator(MaxNLocator(3))
        va.yaxis.set_major_formatter(FuncFormatter(
            lambda value, _: f"{value / 1_000_000:.1f}M" if value >= 1_000_000
            else f"{value / 1_000:.0f}K" if value >= 1_000 else f"{value:.0f}"
        ))

    if "rsi" in axes and "RSI_14" in data.columns:
        ra = axes["rsi"]
        vals = data["RSI_14"].fillna(0)
        ra.bar(x, vals, color=["#f05b67" if v >= 70 else "#2ecc91" if v <= 30 else "#6ea8fe" for v in vals],
               width=0.72, alpha=0.82)
        ra.axhline(70, color="#f05b67", linestyle="--", linewidth=0.8)
        ra.axhline(30, color="#2ecc91", linestyle="--", linewidth=0.8)
        ra.set_ylim(0, 100)
        ra.set_ylabel("RSI 14")
        ra.grid(True, axis="y", alpha=0.2)

    if "macd" in axes and "MACD_HISTOGRAM" in data.columns:
        ma = axes["macd"]
        vals = data["MACD_HISTOGRAM"].fillna(0)
        ma.bar(x, vals, color=["#2ecc91" if v >= 0 else "#f05b67" for v in vals], width=0.72)
        ma.axhline(0, color="#dce6f2", linewidth=0.7)
        ma.set_ylabel("MACD Hist")
        ma.grid(True, axis="y", alpha=0.2)

    if "adx" in axes:
        aa = axes["adx"]
        available = [c for c in ("ADX_14", "PLUS_DI_14", "MINUS_DI_14") if c in data.columns]
        if available:
            group_width = 0.72 / len(available)
            offsets = (np.arange(len(available)) - (len(available) - 1) / 2) * group_width
            colors = {"ADX_14": "#ffd166", "PLUS_DI_14": "#2ecc91", "MINUS_DI_14": "#f05b67"}
            for offset, col in zip(offsets, available):
                aa.bar(x + offset, data[col].fillna(0), width=group_width * 0.92,
                       color=colors[col], label=col.replace("_14", "").replace("_", " "))
            aa.set_ylabel("ADX / DI")
            aa.legend(loc="upper left", ncol=3, fontsize=6, framealpha=0.3)
            aa.grid(True, axis="y", alpha=0.2)

    if "rvol" in axes and "RVOL_20" in data.columns:
        va = axes["rvol"]
        vals = data["RVOL_20"].fillna(0)
        va.bar(x, vals, color="#9b8cff", width=0.72, alpha=0.85)
        va.axhline(1.0, color="#ffd166", linestyle="--", linewidth=0.8, label="Average volume")
        va.set_ylabel("RVOL 20")
        va.legend(loc="upper left", fontsize=6, framealpha=0.3)
        va.grid(True, axis="y", alpha=0.2)

    # Display only date + hour on the x-axis. Source timestamps are UTC.
    tick_count = min(7, max(2, len(data)))
    tick_positions = np.unique(np.linspace(0, len(data) - 1, tick_count).astype(int))
    bottom_ax = axes[active_panels[-1]]
    bottom_ax.set_xticks(tick_positions)
    bottom_ax.set_xticklabels(
        [data["timestamp"].iloc[i].strftime("%b %d\n%I %p") for i in tick_positions],
        fontsize=7
    )
    
    for name, panel in axes.items():
        if name != active_panels[-1]:
            panel.tick_params(labelbottom=False)

    # Compact graphical footer: timeframe direction tiles and bullish/bearish
    # score bars. All values are read-only from existing indicator outputs.
    if settings["show_timeframe_trend"]:
        trend_ax = fig.add_axes([0.075, 0.025, 0.53, 0.07])
        trend_ax.set_xlim(0, 6)
        trend_ax.set_ylim(0, 1)
        trend_ax.axis("off")
        for idx, other_tf in enumerate(("1w", "1d", "1h", "30m", "15m", "5m")):
            pth = project_dir / "data" / "indicators" / f"{symbol}_{other_tf}_indicators.csv"
            frame = _read_csv(pth)
            trend = str(frame.iloc[-1].get("TREND", "N/A")) if not frame.empty and "TREND" in frame.columns else "N/A"
            normalized = trend.lower()
            tile_color = "#2a9d70" if "bullish" in normalized else "#c94b59" if "bearish" in normalized else "#65758b"
            trend_ax.add_patch(Rectangle((idx + 0.04, 0.12), 0.88, 0.72,
                                         facecolor=tile_color, edgecolor="#dce6f2", linewidth=0.35))
            trend_ax.text(idx + 0.48, 0.48, other_tf, ha="center", va="center",
                          fontsize=7, fontweight="bold", color="white")
        trend_ax.set_title("TIMEFRAME DIRECTION", fontsize=6, pad=1, color="#dce6f2")

    if settings["show_bull_bear_scores"]:
        score_cols = [c for c in ("BULLISH_SCORE", "BEARISH_SCORE") if c in data.columns]
        if score_cols:
            score_ax = fig.add_axes([0.69, 0.025, 0.24, 0.07])
            b = float(latest.get("BULLISH_SCORE", 0) or 0)
            r = float(latest.get("BEARISH_SCORE", 0) or 0)
            score_ax.barh(["Bull", "Bear"], [b, r], color=["#2a9d70", "#c94b59"], height=0.58)
            score_ax.set_xlim(0, max(1.0, b, r) * 1.25)
            score_ax.set_title("BULL / BEAR SCORE", fontsize=6, pad=1, color="#dce6f2")
            score_ax.tick_params(axis="both", labelsize=6, colors="#dce6f2", length=0)
            score_ax.grid(False)
            for spine in score_ax.spines.values():
                spine.set_visible(False)
            score_ax.set_facecolor("#101827")

    image_path = Path(image_path)
    fig.savefig(image_path, dpi=int(settings["dpi"]), facecolor=fig.get_facecolor())
    plt.close(fig)
    return image_path


def render_mp4(script_path: Path, audio_path: Path | None = None,
               chart_settings_path: Path | None = None, timeframe: str | None = None) -> Path:
    script_path = Path(script_path)
    audio_path = Path(audio_path) if audio_path else script_path.with_name(
        script_path.stem.replace("_script", "_voice") + ".mp3"
    )
    if not audio_path.exists():
        raise FileNotFoundError(f"Missing narration audio: {audio_path}")
    srt = audio_path.with_suffix(".srt")
    if not srt.exists():
        raise FileNotFoundError(f"Missing caption file: {srt}")
    visual = script_path.with_name("video_visual.png")
    _make_visual(script_path, visual, chart_settings_path, timeframe)
    output = script_path.with_name(script_path.stem.replace("_script", "") + ".mp4")
    ffmpeg = os.getenv("FFMPEG_PATH", "ffmpeg")
    cmd = [
        ffmpeg, "-y", "-loop", "1", "-i", str(visual), "-i", str(audio_path), "-i", str(srt),
        "-map", "0:v:0", "-map", "1:a:0", "-map", "2:0", "-c:v", "libx264",
        "-tune", "stillimage", "-r", "30", "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-b:a", "192k", "-c:s", "mov_text", "-shortest", str(output)
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH or set FFMPEG_PATH.") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError("FFmpeg rendering failed: " + (exc.stderr or "")[-1200:]) from exc
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("script", type=Path)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--chart-settings", type=Path, default=None)
    parser.add_argument("--timeframe", choices=["5m", "15m", "30m", "1h", "1d", "1w"], default=None)
    args = parser.parse_args()
    print("Storyboard:", create_storyboard(args.script))
    if args.render:
        print("MP4:", render_mp4(args.script, chart_settings_path=args.chart_settings, timeframe=args.timeframe))


if __name__ == "__main__":
    main()
