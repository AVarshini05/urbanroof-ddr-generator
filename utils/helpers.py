from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
UPLOADS_DIR = ROOT_DIR / "uploads"
OUTPUTS_DIR = ROOT_DIR / "outputs"
EXTRACTED_IMAGES_DIR = ROOT_DIR / "extracted_images"
SAMPLE_REPORTS_DIR = ROOT_DIR / "sample_reports"


def ensure_directories() -> None:
    for folder in [UPLOADS_DIR, OUTPUTS_DIR, EXTRACTED_IMAGES_DIR, SAMPLE_REPORTS_DIR]:
        folder.mkdir(parents=True, exist_ok=True)


def safe_filename(name: str) -> str:
    stem = Path(name).stem
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")
    return cleaned or "uploaded_file"


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_value(value: Any) -> Any:
    if value is None:
        return "Not Available"
    if isinstance(value, str):
        cleaned = clean_text(value)
        return cleaned if cleaned else "Not Available"
    return value


def save_uploaded_file(uploaded_file: Any, target_dir: Path = UPLOADS_DIR) -> Path:
    ensure_directories()
    filename = f"{timestamp()}_{safe_filename(uploaded_file.name)}.pdf"
    target = target_dir / filename
    with target.open("wb") as handle:
        handle.write(uploaded_file.getbuffer())
    return target


def reset_directory(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def save_json(data: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    return path


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)

