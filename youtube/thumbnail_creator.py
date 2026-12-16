"""Create a simple review thumbnail PNG using Pillow."""
from pathlib import Path
import argparse
import json


def create_thumbnail(metadata_path: Path) -> Path:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise RuntimeError("Install Pillow with: pip install Pillow") from exc
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    symbol = metadata.get("symbol", "STOCK")
    edition = metadata.get("edition", "review").upper()
    lang = "ENGLISH + TELUGU"
    image = Image.new("RGB", (1280, 720), (16, 24, 40))
    draw = ImageDraw.Draw(image)
    try:
        large = ImageFont.truetype("arial.ttf", 100)
        medium = ImageFont.truetype("arial.ttf", 48)
        small = ImageFont.truetype("arial.ttf", 34)
    except OSError:
        large = medium = small = ImageFont.load_default()
    draw.rounded_rectangle((55, 55, 1225, 665), radius=34, outline=(75, 145, 205), width=5)
    draw.text((105, 115), "MARKET ANALYSIS", font=medium, fill=(130, 205, 255))
    draw.text((100, 220), symbol, font=large, fill=(255, 255, 255))
    draw.text((105, 385), edition.replace("_", " ") + " EDITION", font=medium, fill=(255, 210, 105))
    draw.text((105, 500), lang, font=small, fill=(220, 230, 240))
    draw.text((105, 590), "EDUCATIONAL • NOT FINANCIAL ADVICE", font=small, fill=(180, 190, 205))
    out = metadata_path.with_name("thumbnail_review.png")
    image.save(out, format="PNG")
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("metadata", type=Path)
    args = parser.parse_args()
    print(f"Thumbnail saved: {create_thumbnail(args.metadata)}")


if __name__ == "__main__":
    main()
