
import asyncio
import json
import logging
from pathlib import Path
from datetime import datetime, timezone

import edge_tts

ROOT = Path(__file__).resolve().parents[1]

COMMENTARY_FILE = (
    ROOT / "data/live/commentary/us_commentary_latest.json"
)

AUDIO_DIR = ROOT / "data/live/audio"

VOICES = {
    "english": "en-US-JennyNeural",
    "telugu": "te-IN-ShrutiNeural"
}

POLL_INTERVAL = 5
MAX_AGE = 360

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("TradingEdge.Voice")


def snapshot_path(summary_id):
    stamp = datetime.fromisoformat(summary_id.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    return ROOT / "data/live/commentary/archive" / f"us_{stamp}.json"


def atomic_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


async def generate_audio(language, text, summary_id):
    directory = AUDIO_DIR / language
    directory.mkdir(parents=True, exist_ok=True)

    stamp = datetime.fromisoformat(
        summary_id.replace("Z", "+00:00")
    ).strftime("%Y%m%d_%H%M%S_%f")

    filename = directory / f"us_{stamp}.mp3"
    temporary = directory / f"us_{stamp}.tmp.mp3"

    communicate = edge_tts.Communicate(
        text=text,
        voice=VOICES[language],
        rate="-5%",
        volume="+0%"
    )

    await asyncio.wait_for(communicate.save(str(temporary)), timeout=120)
    temporary.replace(filename)

    logger.info(
        "%s audio generated: %s",
        language, filename
    )

    return filename


async def main():
    last_processed = None

    logger.info("Trading Edge Voice Engine started")

    while True:
        try:
            if COMMENTARY_FILE.exists():
                data = json.loads(
                    COMMENTARY_FILE.read_text(
                        encoding="utf-8"
                    )
                )

                summary_id = data["summary_id"]

                timestamp = datetime.fromisoformat(
                    summary_id.replace("Z", "+00:00")
                )

                age = (
                    datetime.now(timezone.utc) - timestamp
                ).total_seconds()

                if (
                    summary_id != last_processed
                    and 0 <= age <= MAX_AGE
                ):
                    archive = snapshot_path(summary_id)
                    atomic_json(archive, data)
                    english, telugu = await asyncio.gather(
                        generate_audio(
                            "english",
                            data["english"],
                            summary_id
                        ),
                        generate_audio(
                            "telugu",
                            data["telugu"],
                            summary_id
                        )
                    )

                    manifest = {
                        "summary_id": summary_id,
                        "commentary_path": str(archive),
                        "english": str(english),
                        "telugu": str(telugu)
                    }

                    atomic_json(AUDIO_DIR / "archive" / archive.name, manifest)
                    latest = AUDIO_DIR / "latest_audio.json"
                    temp = latest.with_suffix(".tmp")

                    temp.write_text(
                        json.dumps(manifest, indent=2),
                        encoding="utf-8"
                    )

                    temp.replace(latest)

                    last_processed = summary_id

        except Exception as exc:
            logger.error("Voice generation error: %s", exc)

        await asyncio.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Voice engine stopped")
