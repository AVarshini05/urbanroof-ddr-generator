from __future__ import annotations

import re
from typing import Any

from utils.helpers import clean_text, normalize_value


def parse_inspection(pdf_data: dict[str, Any]) -> dict[str, Any]:
    all_text = pdf_data.get("all_text", "")
    pages = pdf_data.get("pages", [])

    images = _collect_images(pages)
    impacted_areas = _parse_impacted_areas(all_text, pages, images)
    summary_points = _parse_summary_points(all_text)
    checklist_findings = _parse_checklist_findings(all_text)

    return {
        "source_file": pdf_data.get("source_file", "Inspection Report"),
        "page_count": pdf_data.get("page_count", 0),
        "property_details": _parse_property_details(all_text),
        "impacted_areas": impacted_areas,
        "checklist_findings": checklist_findings,
        "summary_points": summary_points,
        "images": images,
        "raw_text_excerpt": clean_text(all_text[:6000]),
    }


def _parse_property_details(text: str) -> dict[str, Any]:
    header_text = re.split(
        r"Checklists\s*/\s*Inspection Checklists|Impacted Areas/Rooms|Impacted Area\s+\d+|SUMMARY TABLE",
        text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    return {
        "customer_name": _match_after_label(header_text, "Customer Name"),
        "mobile": _match_after_label(header_text, "Mobile"),
        "email": _match_after_label(header_text, "Email"),
        "address": _match_after_label(header_text, "Address"),
        "property_age_years": _match_after_label(header_text, "Property Age (In years)"),
        "floors": _match_after_label(header_text, "Floors"),
        "previous_structural_audit_done": _match_after_label(header_text, "Previous Structural audit done"),
        "previous_repair_work_done": _match_after_label(header_text, "Previous Repair work done"),
        "inspection_date_time": _match_after_label(header_text, "Inspection Date and Time"),
        "inspected_by": _match_after_label(header_text, "Inspected By"),
        "property_type": _match_after_label(header_text, "Property Type"),
    }


def _parse_impacted_areas(text: str, pages: list[dict[str, Any]], images: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pattern = re.compile(
        r"Impacted Area\s*(?P<num>\d+)\s*"
        r"(?:Negative side Description\s*(?P<negative>.*?))?"
        r"(?:Negative side photographs\s*(?P<negative_photos>.*?))?"
        r"(?:Positive side Description\s*(?P<positive>.*?))?"
        r"(?:Positive side photographs\s*(?P<positive_photos>.*?))?"
        r"(?=Impacted Area\s*\d+|Inspection Checklists|SUMMARY TABLE|$)",
        re.IGNORECASE | re.DOTALL,
    )
    areas: list[dict[str, Any]] = []
    for match in pattern.finditer(text):
        negative = _stop_at_photo_labels(match.group("negative"))
        positive = _stop_at_photo_labels(match.group("positive"))
        area_name = _infer_area_name(negative, positive, match.group("num"))
        page_number = _find_area_page(pages, match.group("num"), negative, positive)
        negative_labels = _extract_photo_labels(match.group("negative_photos") or "")
        positive_labels = _extract_photo_labels(match.group("positive_photos") or "")
        areas.append(
            {
                "area_id": f"area_{match.group('num')}",
                "area_number": int(match.group("num")),
                "area_name": area_name,
                "source_page": page_number,
                "negative_observation": normalize_value(negative),
                "positive_observation": normalize_value(positive),
                "negative_photo_labels": negative_labels,
                "positive_photo_labels": positive_labels,
                "related_image_ids": _match_inspection_images(images, page_number, negative_labels + positive_labels),
            }
        )
    return areas


def _parse_summary_points(text: str) -> list[dict[str, str]]:
    match = re.search(r"SUMMARY TABLE(?P<table>.*?)(?:Appendix|Inspection Checklists|$)", text, re.DOTALL | re.IGNORECASE)
    if not match:
        return []

    table_text = clean_text(match.group("table"))
    rows: list[dict[str, str]] = []
    row_pattern = re.compile(
        r"(?P<point>\d+)\s+Observed\s+(?P<impacted>.*?)(?P<related>\d+\.\d+)\s+Observed\s+(?P<exposed>.*?)(?=\s+\d+\s+Observed|\s*$)",
        re.IGNORECASE | re.DOTALL,
    )
    for row in row_pattern.finditer(table_text):
        rows.append(
            {
                "point_no": row.group("point"),
                "impacted_area": clean_text("Observed " + row.group("impacted")),
                "related_point_no": row.group("related"),
                "exposed_area": clean_text("Observed " + row.group("exposed")),
            }
        )
    return rows


def _parse_checklist_findings(text: str) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    likely_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
        and any(keyword in line.lower() for keyword in ["leakage", "gaps", "cracks", "hollowness", "dampness", "plumbing"])
    ]
    for line in likely_lines[:80]:
        findings.append({"finding": clean_text(line), "value": _infer_yes_no(line)})
    return findings


def _collect_images(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    images: list[dict[str, Any]] = []
    for page in pages:
        images.extend(page.get("images", []))
        rendered = page.get("rendered_page_image")
        if rendered:
            images.append(
                {
                    "image_id": f"inspection_page_{page.get('page_number')}_render",
                    "page": page.get("page_number"),
                    "path": rendered,
                    "filename": f"page_{page.get('page_number')}_render.png",
                    "source": "rendered_page",
                    "label": f"Page {page.get('page_number')}",
                    "document_type": "inspection",
                }
            )
    return images


def _match_after_label(text: str, label: str) -> str:
    ordered_labels = [
        "Customer Name",
        "Mobile",
        "Email",
        "Address",
        "Property Age (In years)",
        "Floors",
        "Previous Structural audit done",
        "Previous Repair work done",
        "Inspection Date and Time",
        "Inspected By",
        "Property Type",
    ]
    start = re.search(rf"{re.escape(label)}\s*:?\s*", text, re.IGNORECASE)
    if not start:
        return "Not Available"

    start_index = start.end()
    tail = text[start_index:]
    next_indexes = []
    for candidate in ordered_labels:
        if candidate.lower() == label.lower():
            continue
        candidate_match = re.search(rf"{re.escape(candidate)}\s*:?\s*", tail, re.IGNORECASE)
        if candidate_match:
            next_indexes.append(candidate_match.start())

    value = clean_text(tail[: min(next_indexes) if next_indexes else len(tail)])
    if value.lower() in {"", ":", "-"}:
        return "Not Available"
    return value


def _extract_photo_labels(text: str) -> list[str]:
    return [f"Photo {num}" for num in re.findall(r"Photo\s*(\d+)", text or "", re.IGNORECASE)]


def _stop_at_photo_labels(text: str | None) -> str:
    if not text:
        return ""
    cleaned = re.split(r"Photo\s*\d+", text, flags=re.IGNORECASE)[0]
    return clean_text(cleaned)


def _infer_area_name(negative: str, positive: str, fallback: str) -> str:
    combined = f"{negative} {positive}".lower()
    known_areas = [
        "common bathroom",
        "master bedroom",
        "bedroom",
        "kitchen",
        "parking area",
        "hall",
        "external wall",
        "bathroom",
    ]
    for area in known_areas:
        if area in combined:
            return area.title()
    return f"Impacted Area {fallback}"


def _infer_yes_no(line: str) -> str:
    lowered = line.lower()
    if re.search(r"\byes\b", lowered):
        return "Yes"
    if re.search(r"\bno\b", lowered):
        return "No"
    if "n/a" in lowered or "na" == lowered.strip():
        return "N/A"
    return "Observed"


def _find_area_page(pages: list[dict[str, Any]], area_number: str, negative: str, positive: str) -> int | None:
    area_marker = f"Impacted Area {area_number}".lower()
    for page in pages:
        page_text = page.get("text", "").lower()
        if area_marker in page_text:
            return page.get("page_number")

    search_terms = [term for term in [negative, positive] if term and term != "Not Available"]
    for term in search_terms:
        snippet = clean_text(term)[:60].lower()
        if not snippet:
            continue
        for page in pages:
            if snippet in page.get("text", "").lower():
                return page.get("page_number")
    return None


def _match_inspection_images(
    images: list[dict[str, Any]],
    page_number: int | None,
    photo_labels: list[str],
) -> list[str]:
    matched: list[str] = []
    label_set = {label.lower() for label in photo_labels}

    for image in images:
        if page_number and image.get("page") != page_number:
            continue
        image_id = image.get("image_id")
        label = str(image.get("label", "")).lower()
        if image_id and label_set and label in label_set:
            matched.append(image_id)

    if matched:
        return matched[:4]

    for image in images:
        if image.get("page") == page_number and image.get("source") == "rendered_page" and image.get("image_id"):
            return [image["image_id"]]

    return []
