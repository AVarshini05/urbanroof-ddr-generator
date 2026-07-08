from __future__ import annotations

import json
import os
import re
import traceback
from typing import Any

from ai.prompts import build_ddr_prompt


class GeminiService:
    def __init__(self, api_key: str | None = None, model_name: str | None = None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        self.model_name = model_name or os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
        self.last_error: str | None = None
        self.last_error_details: str | None = None
        self.fallback_ddr: dict[str, Any] | None = None

    def generate_ddr(self, combined_data: dict[str, Any]) -> dict[str, Any]:
        if not self.api_key:
            self.last_error = "Gemini API key is missing."
            self.last_error_details = "Paste your Gemini API key into the .env file."
            self.fallback_ddr = build_fallback_ddr(combined_data)
            return self.fallback_ddr

        try:
            import google.generativeai as genai
        except Exception as exc:
            self.last_error = f"Gemini SDK import failed: {exc}"
            self.last_error_details = traceback.format_exc()
            self.fallback_ddr = build_fallback_ddr(combined_data)
            return self.fallback_ddr

        try:
            genai.configure(api_key=self.api_key)
            model = genai.GenerativeModel(self.model_name)
            prompt = build_ddr_prompt(json.dumps(combined_data, ensure_ascii=False, indent=2))
            response = model.generate_content(
                prompt,
                generation_config={
                    "temperature": 0.2,
                    "response_mime_type": "application/json",
                },
            )
            parsed = _parse_json_response(_response_text(response))
            self.last_error = None
            self.last_error_details = None
            self.fallback_ddr = None
            return parsed
        except Exception as exc:
            self.last_error = f"Gemini generation failed: {exc}"
            self.last_error_details = traceback.format_exc()
            self.fallback_ddr = build_fallback_ddr(combined_data)
            return self.fallback_ddr


def _parse_json_response(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```json\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    cleaned = _extract_json_object(cleaned)
    return json.loads(cleaned)


def _response_text(response: Any) -> str:
    text = getattr(response, "text", None)
    if text:
        return text
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            part_text = getattr(part, "text", None)
            if part_text:
                return part_text
    raise ValueError("Gemini response did not contain text output.")


def _extract_json_object(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Gemini response did not contain a JSON object.")
    return text[start : end + 1]


def build_fallback_ddr(combined_data: dict[str, Any]) -> dict[str, Any]:
    inspection = combined_data.get("inspection", {})
    thermal = combined_data.get("thermal", {})
    property_details = inspection.get("property_details", {})
    impacted_areas = inspection.get("impacted_areas", [])
    summary_points = inspection.get("summary_points", [])
    thermal_records = thermal.get("thermal_records", [])

    observations = _build_observations(impacted_areas, summary_points, thermal_records)
    summary_text = _build_property_summary(property_details, observations)
    root_cause = _build_overall_root_cause(observations, thermal_records)
    severity = _overall_severity(observations, thermal_records)

    return {
        "title": "Detailed Diagnostic Report",
        "property_issue_summary": summary_text,
        "area_wise_observations": observations,
        "overall_root_cause": root_cause,
        "overall_severity_assessment": severity,
        "additional_notes": _build_additional_notes(inspection, thermal),
        "missing_or_unclear_information": _build_missing_information(inspection, thermal),
    }


def _build_observations(
    impacted_areas: list[dict[str, Any]],
    summary_points: list[dict[str, Any]],
    thermal_records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    observations: list[dict[str, Any]] = []
    source_rows = summary_points or impacted_areas
    area_map = {str(area.get("area_number")): area for area in impacted_areas if area.get("area_number") is not None}

    for idx, item in enumerate(source_rows, start=1):
        merged_item = dict(item)
        area_key = str(item.get("point_no") or item.get("area_number") or idx)
        if area_key in area_map:
            merged_item = {**area_map[area_key], **item}

        area_name = _area_name(merged_item)
        observation_text = _safe_text(
            merged_item.get("impacted_area")
            or merged_item.get("negative_observation")
            or merged_item.get("observation")
        )
        root_cause_text = _safe_text(
            merged_item.get("exposed_area")
            or merged_item.get("positive_observation")
            or "Not Available"
        )
        severity, severity_reasoning = _severity_from_text(observation_text, root_cause_text, thermal_records, merged_item)
        observations.append(
            {
                "area_name": area_name,
                "observation": observation_text,
                "probable_root_cause": root_cause_text,
                "severity": severity,
                "severity_reasoning": severity_reasoning,
                "recommended_actions": _recommendations(area_name, observation_text, root_cause_text, severity),
                "related_image_ids": _related_images(merged_item, thermal_records),
                "source_references": _source_references(merged_item, idx),
                "missing_or_unclear_information": _missing_info_for_item(merged_item, observation_text, root_cause_text),
            }
        )

    if observations:
        return observations[:8]

    return [
        {
            "area_name": "Not Available",
            "observation": "Not Available",
            "probable_root_cause": "Not Available",
            "severity": "Not Available",
            "severity_reasoning": "Not Available",
            "recommended_actions": ["Not Available"],
            "related_image_ids": [],
            "source_references": [],
            "missing_or_unclear_information": ["No structured observations were extracted from the uploaded documents."],
        }
    ]


def _build_property_summary(property_details: dict[str, Any], observations: list[dict[str, Any]]) -> str:
    property_type = _safe_text(property_details.get("property_type"))
    inspection_date = _safe_text(property_details.get("inspection_date_time"))
    issue_count = len(observations)
    return (
        f"The uploaded {property_type.lower() if property_type != 'Not Available' else 'property'} inspection and thermal "
        f"reports indicate {issue_count} key observation area(s). The findings point to moisture-related defects, "
        f"surface deterioration, or thermal anomalies that should be reviewed before repair execution. "
        f"Inspection date: {inspection_date}."
    )


def _build_overall_root_cause(observations: list[dict[str, Any]], thermal_records: list[dict[str, Any]]) -> str:
    thermal_flag = any(
        isinstance(record.get("temperature_delta_c"), float) and record.get("temperature_delta_c", 0) >= 3
        for record in thermal_records
    )
    if thermal_flag:
        thermal_text = "Thermal anomalies suggest localized heat loss or moisture intrusion."
    else:
        thermal_text = "Thermal evidence does not strongly contradict the visual inspection findings."

    if not observations:
        return "Not Available"

    key_terms = " ".join(
        f"{item.get('observation', '')} {item.get('probable_root_cause', '')}".lower() for item in observations
    )
    if any(term in key_terms for term in ["leak", "damp", "moisture"]):
        return (
            "Likely moisture ingress through waterproofing failures, tile-joint gaps, plumbing interfaces, or nearby "
            f"surface cracks. {thermal_text}"
        )
    if "crack" in key_terms:
        return f"Likely water ingress through visible cracks, sealant failures, or adjacent finish deterioration. {thermal_text}"
    return f"Likely localized finish or envelope defects requiring on-site verification. {thermal_text}"


def _overall_severity(observations: list[dict[str, Any]], thermal_records: list[dict[str, Any]]) -> str:
    levels = {"Low": 1, "Moderate": 2, "High": 3}
    highest = 1
    for observation in observations:
        highest = max(highest, levels.get(str(observation.get("severity")), 1))

    thermal_flag = any(
        isinstance(record.get("temperature_delta_c"), float) and record.get("temperature_delta_c", 0) >= 3
        for record in thermal_records
    )
    if thermal_flag and highest < 3:
        highest = 3

    for label, value in levels.items():
        if value == highest:
            return f"{label}. The report contains defects that should be repaired promptly to prevent progression."
    return "Moderate. The observed defects warrant timely corrective action."


def _severity_from_text(
    observation_text: str,
    root_cause_text: str,
    thermal_records: list[dict[str, Any]],
    item: dict[str, Any],
) -> tuple[str, str]:
    combined = f"{observation_text} {root_cause_text}".lower()
    thermal_hotspot = _max_temperature_delta(thermal_records)

    if any(term in combined for term in ["leak", "damp", "moisture", "water ingress", "seepage"]):
        if thermal_hotspot >= 3:
            return "High", "Moisture-related damage is paired with thermal anomaly evidence, which increases urgency."
        return "High", "Moisture or leakage indicators can expand quickly if left untreated."
    if any(term in combined for term in ["crack", "hollow", "hollowness"]):
        if thermal_hotspot >= 3:
            return "Moderate", "Surface defects are present and thermal variation suggests closer verification."
        return "Moderate", "The area shows structural or finish defects that need repair planning."
    if any(term in combined for term in ["gap", "joint", "sealant", "tile"]):
        if thermal_hotspot >= 3:
            return "Moderate", "Tile or joint gaps are visible and thermal variation supports further investigation."
        return "Moderate", "Joint or tile defects are present and should be corrected before they widen."
    if thermal_hotspot >= 3:
        return "Moderate", "Thermal variation suggests localized attention even though the text issue is limited."
    return "Low", "The observation appears localized and does not suggest immediate large-scale failure."


def _recommendations(area_name: str, observation_text: str, root_cause_text: str, severity: str) -> list[str]:
    combined = f"{area_name} {observation_text} {root_cause_text}".lower()
    recommendations: list[str] = []

    if any(term in combined for term in ["leak", "damp", "moisture", "water ingress", "seepage"]):
        recommendations.append(f"Inspect the waterproofing, plumbing interfaces, and sealant lines in {area_name}.")
        recommendations.append("Repair the source of ingress before restoring the finished surface.")
    elif any(term in combined for term in ["crack", "hollow", "hollowness"]):
        recommendations.append(f"Repair the visible surface defect in {area_name} and verify adjacent substrate condition.")
        recommendations.append("Monitor the area after repair to confirm the defect does not reopen.")
    elif any(term in combined for term in ["gap", "joint", "tile", "sealant"]):
        recommendations.append(f"Re-grout or reseal the affected joints in {area_name}.")
        recommendations.append("Check surrounding areas for linked deterioration or concealed moisture paths.")
    else:
        recommendations.append(f"Carry out a focused site inspection of {area_name} to confirm the source of distress.")

    if severity == "High":
        recommendations.append("Prioritize immediate corrective work and recheck the area after repairs.")

    return _dedupe(recommendations)


def _related_images(item: dict[str, Any], thermal_records: list[dict[str, Any]]) -> list[str]:
    image_ids: list[str] = []
    for key in ["related_image_ids", "evidence_image_ids"]:
        value = item.get(key) or []
        if isinstance(value, list):
            for entry in value:
                if isinstance(entry, str):
                    image_ids.append(entry)

    for record in thermal_records:
        if record.get("temperature_delta_c") == "Not Available":
            continue
        if isinstance(record.get("temperature_delta_c"), float) and record.get("temperature_delta_c", 0) >= 3:
            image_ids.extend(record.get("evidence_image_ids", [])[:1])
            break

    return _dedupe(image_ids)[:3]


def _source_references(item: dict[str, Any], index: int) -> list[str]:
    refs: list[str] = []
    page = item.get("source_page") or item.get("page")
    if page:
        refs.append(f"Page {page}")
    if item.get("area_number"):
        refs.append(f"Area {item.get('area_number')}")
    if not refs:
        refs.append(f"Observation {index}")
    return refs


def _missing_info_for_item(item: dict[str, Any], observation_text: str, root_cause_text: str) -> list[str]:
    missing: list[str] = []
    if observation_text == "Not Available":
        missing.append("Observation text is not available.")
    if root_cause_text == "Not Available":
        missing.append("Probable root cause is not available.")
    if not item.get("related_image_ids") and not item.get("evidence_image_ids"):
        missing.append("Image Not Available")
    return missing


def _build_additional_notes(inspection: dict[str, Any], thermal: dict[str, Any]) -> str:
    inspection_pages = inspection.get("page_count", 0)
    thermal_pages = thermal.get("page_count", 0)
    return (
        f"The DDR was generated from {inspection_pages} inspection page(s) and {thermal_pages} thermal page(s). "
        "The report should be validated by a qualified professional before repair execution."
    )


def _build_missing_information(inspection: dict[str, Any], thermal: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    property_details = inspection.get("property_details", {})
    for key in ["customer_name", "mobile", "email", "address"]:
        if property_details.get(key) == "Not Available":
            missing.append(f"{key.replace('_', ' ').title()} is Not Available.")

    if not thermal.get("thermal_records"):
        missing.append("Thermal Records are Not Available.")

    return missing or ["Not Available"]


def _area_name(item: dict[str, Any]) -> str:
    return _safe_text(
        item.get("area_name")
        or item.get("area")
        or item.get("impacted_area")
        or item.get("negative_observation")
        or "Not Available"
    )


def _safe_text(value: Any) -> str:
    if value is None:
        return "Not Available"
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned if cleaned else "Not Available"
    return str(value)


def _dedupe(values: list[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        if not value:
            continue
        if value not in seen:
            seen.add(value)
            deduped.append(value)
    return deduped


def _max_temperature_delta(thermal_records: list[dict[str, Any]]) -> float:
    deltas = [record.get("temperature_delta_c") for record in thermal_records if isinstance(record.get("temperature_delta_c"), float)]
    return max(deltas) if deltas else 0.0
