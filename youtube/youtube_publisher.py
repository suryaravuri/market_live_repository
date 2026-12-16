"""YouTube publishing safety gate.

This release only validates a completed review package. Upload/scheduling is
intentionally disabled until the owner has tested the content for several
weeks and explicitly approves enabling a YouTube API integration.
"""
from pathlib import Path
import json


def validate_for_manual_review(metadata_path: Path) -> dict:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    required = ["symbol", "edition", "languages", "title_en", "title_te", "description_en", "description_te"]
    missing = [key for key in required if not metadata.get(key)]
    return {"ready_for_manual_review": not missing, "missing_fields": missing,
            "automatic_publishing_enabled": False, "metadata": metadata}


def upload_video(*args, **kwargs):
    raise RuntimeError(
        "Automatic YouTube upload is disabled by design. First review drafts and videos manually; "
        "enable publishing only after several weeks of successful testing and explicit owner approval."
    )
