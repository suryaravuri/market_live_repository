"""Generate bilingual scripts, narration, chart-led MP4 drafts and review thumbnails."""
import argparse
from pathlib import Path
from .content_generator import generate
from .voice_generator import prepare_narration, generate_audio
from .video_creator import create_storyboard, render_mp4
from .thumbnail_creator import create_thumbnail
from .youtube_publisher import validate_for_manual_review


def run(symbol: str, edition: str, render: bool = False,
        chart_settings: Path | None = None, timeframe: str | None = None):
    paths = generate(symbol, edition)
    scripts = [p for p in paths if p.name.endswith("_script.md")]
    metadata = next(p for p in paths if p.name == "youtube_metadata.json")
    for script in scripts:
        prepare_narration(script)
        create_storyboard(script)
        if render:
            audio = generate_audio(script)
            print("MP4:", render_mp4(script, audio, chart_settings, timeframe))
    print("Thumbnail:", create_thumbnail(metadata))
    print("Manual review gate:", validate_for_manual_review(metadata)["ready_for_manual_review"])
    print("Automatic publishing remains disabled.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", nargs="+", default=["AAPL", "MSFT", "NVDA"])
    parser.add_argument("--edition", choices=["morning", "evening"], default="evening")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--chart-settings", type=Path, default=None,
                        help="Optional JSON file controlling visible chart panels.")
    parser.add_argument("--timeframe", choices=["5m", "15m", "30m", "1h", "1d", "1w"], default=None,
                        help="Override chart timeframe from chart_settings.json.")
    args = parser.parse_args()
    for symbol in args.symbols:
        run(symbol, args.edition, args.render, args.chart_settings, args.timeframe)


if __name__ == "__main__":
    main()
