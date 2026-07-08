from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

from utils.helpers import OUTPUTS_DIR, timestamp


def generate_docx_report(
    ddr_data: dict[str, Any],
    combined_data: dict[str, Any],
    output_path: str | Path | None = None,
) -> Path:
    output_path = Path(output_path) if output_path else OUTPUTS_DIR / f"urbanroof_ddr_{timestamp()}.docx"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    image_index = _build_image_index(combined_data)
    matched_image_ids = set()
    for observation in ddr_data.get("area_wise_observations", []):
        matched_image_ids.update(observation.get("related_image_ids", []))

    document = Document()
    _set_document_style(document)
    _add_cover(document, ddr_data, combined_data)
    _add_property_details(document, combined_data)
    _add_summary(document, ddr_data)
    _add_area_observations(document, ddr_data, image_index, matched_image_ids)
    _add_thermal_summary(document, combined_data)
    _add_additional_thermal_evidence(document, combined_data, image_index, matched_image_ids)
    _add_missing_info(document, ddr_data)
    _add_additional_notes(document, ddr_data, combined_data)

    document.save(output_path)
    return output_path


def _set_document_style(document: Document) -> None:
    section = document.sections[0]
    section.top_margin = Inches(0.6)
    section.bottom_margin = Inches(0.6)
    section.left_margin = Inches(0.7)
    section.right_margin = Inches(0.7)
    styles = document.styles
    styles["Normal"].font.name = "Arial"
    styles["Normal"].font.size = Pt(10)
    styles["Heading 1"].font.name = "Arial"
    styles["Heading 1"].font.size = Pt(16)
    styles["Heading 1"].font.bold = True
    styles["Heading 2"].font.name = "Arial"
    styles["Heading 2"].font.size = Pt(12)
    styles["Heading 2"].font.bold = True


def _add_cover(document: Document, ddr_data: dict[str, Any], combined_data: dict[str, Any]) -> None:
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(ddr_data.get("title", "Detailed Diagnostic Report"))
    run.bold = True
    run.font.size = Pt(24)
    run.font.color.rgb = RGBColor(31, 78, 121)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.add_run("AI-powered DDR generated from inspection and thermal evidence").italic = True

    property_details = combined_data.get("inspection", {}).get("property_details", {})
    generated_on = datetime.now().strftime("%d %b %Y, %I:%M %p")

    table = document.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    for label, value in [
        ("Property Type", property_details.get("property_type", "Not Available")),
        ("Inspection Date", property_details.get("inspection_date_time", "Not Available")),
        ("Inspectors", property_details.get("inspected_by", "Not Available")),
        ("Generated Date", generated_on),
        ("Data Sources", "Inspection Report PDF, Thermal Images PDF"),
    ]:
        row = table.add_row().cells
        row[0].text = label
        row[1].text = str(value or "Not Available")
        row[0].paragraphs[0].runs[0].bold = True

    document.add_page_break()


def _add_property_details(document: Document, combined_data: dict[str, Any]) -> None:
    document.add_heading("1. Property Details", level=1)
    details = combined_data.get("inspection", {}).get("property_details", {})
    table = document.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    header = table.rows[0].cells
    header[0].text = "Particular"
    header[1].text = "Description"
    _style_header_row(header)

    for key, value in details.items():
        cells = table.add_row().cells
        cells[0].text = key.replace("_", " ").title()
        cells[1].text = str(value or "Not Available")


def _add_summary(document: Document, ddr_data: dict[str, Any]) -> None:
    document.add_heading("2. Property Issue Summary", level=1)
    document.add_paragraph(ddr_data.get("property_issue_summary", "Not Available"))

    document.add_heading("3. Overall Root Cause", level=1)
    document.add_paragraph(ddr_data.get("overall_root_cause", "Not Available"))

    document.add_heading("4. Overall Severity Assessment", level=1)
    document.add_paragraph(ddr_data.get("overall_severity_assessment", "Not Available"))


def _add_area_observations(
    document: Document,
    ddr_data: dict[str, Any],
    image_index: dict[str, dict[str, Any]],
    matched_image_ids: set[str],
) -> None:
    document.add_heading("5. Area-wise Observations", level=1)
    observations = ddr_data.get("area_wise_observations", [])
    if not observations:
        document.add_paragraph("Not Available")
        return

    for idx, observation in enumerate(observations, start=1):
        document.add_heading(f"5.{idx} {observation.get('area_name', 'Not Available')}", level=2)
        _add_labeled_paragraph(document, "Observation", observation.get("observation", "Not Available"))
        _add_labeled_paragraph(document, "Probable Root Cause", observation.get("probable_root_cause", "Not Available"))
        _add_labeled_paragraph(document, "Severity", observation.get("severity", "Not Available"))
        _add_labeled_paragraph(document, "Severity Reasoning", observation.get("severity_reasoning", "Not Available"))

        recommendations = observation.get("recommended_actions", []) or ["Not Available"]
        _add_bold_line(document, "Recommendations")
        for action in _dedupe(recommendations):
            document.add_paragraph(str(action), style="List Bullet")

        sources = observation.get("source_references", [])
        if sources:
            _add_labeled_paragraph(document, "Source References", ", ".join(sources))

        missing = observation.get("missing_or_unclear_information", [])
        if missing:
            _add_labeled_paragraph(document, "Missing or Unclear Information", "; ".join(missing))

        _add_section_images(document, observation.get("related_image_ids", []), image_index)
        matched_image_ids.update(observation.get("related_image_ids", []))


def _add_thermal_summary(document: Document, combined_data: dict[str, Any]) -> None:
    records = combined_data.get("thermal", {}).get("thermal_records", [])
    document.add_heading("6. Thermal Evidence Summary", level=1)
    if not records:
        document.add_paragraph("Not Available")
        return

    table = document.add_table(rows=1, cols=6)
    table.style = "Table Grid"
    headers = ["Page", "Image", "Date", "Hotspot C", "Coldspot C", "Delta C"]
    for idx, header in enumerate(headers):
        table.rows[0].cells[idx].text = header
    _style_header_row(table.rows[0].cells)

    for record in records[:12]:
        row = table.add_row().cells
        row[0].text = str(record.get("page", "Not Available"))
        row[1].text = str(record.get("thermal_filename", "Not Available"))
        row[2].text = str(record.get("date", "Not Available"))
        row[3].text = str(record.get("hotspot_c", "Not Available"))
        row[4].text = str(record.get("coldspot_c", "Not Available"))
        row[5].text = str(record.get("temperature_delta_c", "Not Available"))


def _add_additional_thermal_evidence(
    document: Document,
    combined_data: dict[str, Any],
    image_index: dict[str, dict[str, Any]],
    matched_image_ids: set[str],
) -> None:
    document.add_heading("7. Additional Thermal Evidence", level=1)
    thermal_records = combined_data.get("thermal", {}).get("thermal_records", [])
    extra_ids: list[str] = []
    for record in thermal_records:
        for image_id in record.get("evidence_image_ids", []):
            if image_id not in matched_image_ids:
                extra_ids.append(image_id)

    extra_ids = _dedupe(extra_ids)
    if not extra_ids:
        document.add_paragraph("Not Available")
        return

    _add_section_images(document, extra_ids, image_index)


def _add_missing_info(document: Document, ddr_data: dict[str, Any]) -> None:
    document.add_heading("8. Missing or Unclear Information", level=1)
    missing = ddr_data.get("missing_or_unclear_information", [])
    if not missing:
        document.add_paragraph("Not Available")
        return
    for item in missing:
        document.add_paragraph(str(item), style="List Bullet")


def _add_additional_notes(document: Document, ddr_data: dict[str, Any], combined_data: dict[str, Any]) -> None:
    document.add_heading("9. Additional Notes", level=1)
    notes = ddr_data.get("additional_notes") or "Not Available"
    document.add_paragraph(notes)
    document.add_paragraph(
        f"Source pages processed: {combined_data.get('inspection', {}).get('page_count', 0)} inspection page(s) and "
        f"{combined_data.get('thermal', {}).get('page_count', 0)} thermal page(s)."
    )


def _add_labeled_paragraph(document: Document, label: str, value: Any) -> None:
    paragraph = document.add_paragraph()
    label_run = paragraph.add_run(f"{label}: ")
    label_run.bold = True
    paragraph.add_run(str(value or "Not Available"))


def _add_bold_line(document: Document, text: str) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(f"{text}:")
    run.bold = True


def _add_section_images(document: Document, image_ids: list[str], image_index: dict[str, dict[str, Any]]) -> None:
    if not image_ids:
        document.add_paragraph("Image Not Available")
        return

    inspection_images = []
    thermal_images = []
    for image_id in image_ids:
        image = image_index.get(image_id)
        if not image:
            continue
        document_type = str(image.get("document_type", "")).lower()
        if document_type == "thermal" or str(image.get("source", "")).lower() == "rendered_page" and str(image.get("filename", "")).lower().startswith("thermal"):
            thermal_images.append(image)
        else:
            inspection_images.append(image)

    if inspection_images:
        _add_bold_line(document, "Supporting Inspection Image")
        for image in inspection_images[:2]:
            _insert_image(document, image)
    if thermal_images:
        _add_bold_line(document, "Supporting Thermal Image")
        for image in thermal_images[:2]:
            _insert_image(document, image)

    if not inspection_images and not thermal_images:
        document.add_paragraph("Image Not Available")


def _insert_image(document: Document, image: dict[str, Any]) -> None:
    path = Path(image.get("path", ""))
    if not path.exists():
        return
    try:
        document.add_picture(str(path), width=Inches(4.9))
        caption = document.add_paragraph(str(image.get("label") or image.get("filename") or image.get("image_id", "Image")))
        caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    except Exception:
        document.add_paragraph("Image Not Available")


def _build_image_index(combined_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for image in combined_data.get("inspection", {}).get("images", []):
        if image.get("image_id"):
            index[image["image_id"]] = image
    for record in combined_data.get("thermal", {}).get("thermal_records", []):
        for image in record.get("images", []):
            if image.get("image_id"):
                index[image["image_id"]] = image
    return index


def _style_header_row(cells) -> None:
    for cell in cells:
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.bold = True


def _dedupe(values: list[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            seen.add(value)
            deduped.append(value)
    return deduped
