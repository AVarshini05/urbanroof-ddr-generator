from __future__ import annotations

import re
from typing import Any

from utils.helpers import clean_text


def parse_thermal(pdf_data: dict[str, Any]) -> dict[str, Any]:
    records = [_parse_page(page) for page in pdf_data.get("pages", [])]
    records = [record for record in records if record]

    return {
        "source_file": pdf_data.get("source_file", "Thermal Images"),
        "page_count": pdf_data.get("page_count", 0),
        "thermal_records": records,
        "record_count": len(records),
    }


def _parse_page(page: dict[str, Any]) -> dict[str, Any] | None:
    page_number = page.get("page_number")
    text = _normalize_pdf_text(page.get("text", ""))
    rendered_page = page.get("rendered_page_image")
    embedded_images = page.get("images", [])

    if not text and not rendered_page and not embedded_images:
        return None

    selected_images = _select_evidence_images(embedded_images)
    images = []
    for index, image in enumerate(selected_images, start=1):
        image_type = "thermal" if index == 1 else "visual"
        images.append({**image, "type": image_type})

    if rendered_page:
        images.append(
            {
                "image_id": f"thermal_page_{page_number}_render",
                "page": page_number,
                "path": rendered_page,
                "filename": f"thermal_page_{page_number}_render.png",
                "source": "rendered_page",
                "type": "full_page_evidence",
                "document_type": "thermal",
            }
        )

    hotspot = _match_float(r"Hotspot\s*:\s*([0-9.]+)\s*(?:°|Â°)?\s*C", text)
    coldspot = _match_float(r"Coldspot\s*:\s*([0-9.]+)\s*(?:°|Â°)?\s*C", text)

    return {
        "record_id": f"thermal_{page_number}",
        "page": page_number,
        "thermal_filename": _match(r"Thermal image\s*:\s*([A-Za-z0-9_.-]+\.(?:JPG|JPEG|PNG))", text),
        "device": _match(r"Device\s*:\s*(.*?)(?:Serial Number|$)", text),
        "serial_number": _match(r"Serial Number\s*:\s*([A-Za-z0-9_.-]+)", text),
        "date": _match(r"(\d{1,2}/\d{1,2}/\d{2,4})", text),
        "hotspot_c": hotspot,
        "coldspot_c": coldspot,
        "temperature_delta_c": _temperature_delta(hotspot, coldspot),
        "emissivity": _match_float(r"Emissivity\s*:\s*([0-9.]+)", text),
        "reflected_temperature_c": _match_float(r"Reflected temperature\s*:\s*([0-9.]+)\s*(?:°|Â°)?\s*C", text),
        "evidence_image_ids": [image["image_id"] for image in images if image.get("image_id")],
        "images": images,
        "raw_text": clean_text(text),
    }


def _normalize_pdf_text(text: str) -> str:
    text = (text or "").replace("\x00", "")
    text = re.sub(r"\s+", " ", text)
    return clean_text(text)


def _match(pattern: str, text: str) -> str:
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return "Not Available"
    return clean_text(match.group(1))


def _match_float(pattern: str, text: str) -> float | str:
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return "Not Available"
    try:
        return float(match.group(1))
    except ValueError:
        return "Not Available"


def _select_evidence_images(images: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates = []
    for image in images:
        width = image.get("width") or 0
        height = image.get("height") or 0
        if width >= 120 and height >= 120:
            candidates.append(image)

    candidates.sort(key=lambda item: (item.get("width") or 0) * (item.get("height") or 0), reverse=True)
    return candidates[:2]


def _temperature_delta(hotspot: float | str, coldspot: float | str) -> float | str:
    if isinstance(hotspot, float) and isinstance(coldspot, float):
        return round(hotspot - coldspot, 1)
    return "Not Available"
