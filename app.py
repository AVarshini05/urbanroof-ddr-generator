from __future__ import annotations

import os
import traceback
from pathlib import Path

import streamlit as st

try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None

from ai.gemini_service import GeminiService
from parsers.inspection_parser import parse_inspection
from parsers.pdf_parser import extract_pdf
from parsers.thermal_parser import parse_thermal
from report.report_generator import generate_docx_report
from utils.helpers import (
    EXTRACTED_IMAGES_DIR,
    OUTPUTS_DIR,
    ensure_directories,
    reset_directory,
    save_json,
    save_uploaded_file,
)


DOTENV_PATH = Path(".env")


def _ensure_dotenv_file() -> None:
    if DOTENV_PATH.exists():
        return
    DOTENV_PATH.write_text("GEMINI_API_KEY=\nGEMINI_MODEL=gemini-1.5-flash\n", encoding="utf-8")


_ensure_dotenv_file()

if load_dotenv:
    load_dotenv()


st.set_page_config(page_title="UrbanRoof DDR AI", layout="wide")


def main() -> None:
    ensure_directories()
    st.session_state.setdefault("generated_report", None)
    _inject_styles()
    _show_header()

    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not gemini_key:
        st.warning("Paste your Gemini API key into the .env file.")

    with st.sidebar:
        st.header("Inputs")
        inspection_upload = st.file_uploader("Inspection Report PDF", type=["pdf"])
        thermal_upload = st.file_uploader("Thermal Images PDF", type=["pdf"])
        model_name = st.text_input("Gemini model", value=os.getenv("GEMINI_MODEL", "gemini-1.5-flash"))
        clear_images = st.checkbox("Clear extracted images before run", value=True)
        run_button = st.button("Generate DDR", type="primary", use_container_width=True)

    if not run_button:
        if st.session_state.generated_report:
            st.info("Showing the last generated report. Upload new files and click Generate DDR to refresh it.")
            _show_results(**st.session_state.generated_report)
        else:
            _show_landing_page()
        return

    if not inspection_upload or not thermal_upload:
        st.error("Please upload both the inspection report PDF and thermal images PDF.")
        return

    try:
        if clear_images:
            reset_directory(EXTRACTED_IMAGES_DIR)
        OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

        progress = st.progress(0)
        with st.status("Processing documents...", expanded=True) as status:
            _status_step("Saving uploaded files", progress, 5)
            inspection_path = save_uploaded_file(inspection_upload)
            thermal_path = save_uploaded_file(thermal_upload)

            _status_step("Reading Inspection Report", progress, 15)
            inspection_pdf = extract_pdf(inspection_path, EXTRACTED_IMAGES_DIR)
            _tag_document_type(inspection_pdf, "inspection")

            _status_step("Reading Thermal Report", progress, 30)
            thermal_pdf = extract_pdf(thermal_path, EXTRACTED_IMAGES_DIR)
            _tag_document_type(thermal_pdf, "thermal")

            _status_step("Structuring Data", progress, 45)
            inspection_json = parse_inspection(inspection_pdf)
            thermal_json = parse_thermal(thermal_pdf)

            combined_json = {
                "inspection": inspection_json,
                "thermal": thermal_json,
                "generation_rules": {
                    "do_not_invent_facts": True,
                    "missing_value_text": "Not Available",
                    "client_friendly_language": True,
                    "include_images": True,
                },
            }
            extracted_json_path = save_json(combined_json, OUTPUTS_DIR / "latest_extracted_data.json")

            if gemini_key:
                _status_step("Running Gemini Analysis", progress, 70)
                gemini = GeminiService(api_key=gemini_key, model_name=model_name)
                ddr_json = gemini.generate_ddr(combined_json)
                if gemini.last_error:
                    st.error("Gemini Authentication Failed")
                    st.error(f"Reason:\n{gemini.last_error}")
                    if gemini.last_error_details:
                        with st.expander("Gemini error details"):
                            st.code(gemini.last_error_details)
                    ddr_json = gemini.fallback_ddr or ddr_json
            else:
                _status_step("Running Local Fallback Mode", progress, 70)
                ddr_json = GeminiService(api_key=None, model_name=model_name).generate_ddr(combined_json)

            ddr_json_path = save_json(ddr_json, OUTPUTS_DIR / "latest_ddr_content.json")

            _status_step("Creating DDR", progress, 88)
            docx_path = generate_docx_report(ddr_json, combined_json)

            _status_step("Completed", progress, 100)
            status.update(label="DDR generated successfully", state="complete")

        st.session_state.generated_report = {
            "inspection_json": inspection_json,
            "thermal_json": thermal_json,
            "ddr_json": ddr_json,
            "docx_path": docx_path,
            "extracted_json_path": extracted_json_path,
            "ddr_json_path": ddr_json_path,
        }

        _show_results(**st.session_state.generated_report)

    except Exception as exc:
        _show_error(exc)


def _inject_styles() -> None:
    st.markdown(
        """
        <style>
        .block-container { padding-top: 1rem; padding-bottom: 2rem; max-width: 1480px; }
        .ddr-shell { color: #e5edf7; }
        .ddr-hero {
            padding: 1.3rem 1.4rem;
            border: 1px solid rgba(109, 132, 179, 0.24);
            border-radius: 16px;
            background: linear-gradient(135deg, rgba(15, 23, 42, 0.98) 0%, rgba(29, 41, 63, 0.98) 100%);
            box-shadow: 0 18px 44px rgba(0, 0, 0, 0.28);
        }
        .ddr-hero h1 { margin: 0 0 0.35rem 0; color: #f8fbff; font-size: 1.9rem; line-height: 1.1; }
        .ddr-hero p { margin: 0; color: #c7d2e4; font-size: 0.98rem; max-width: 60rem; }
        .ddr-flow {
            display: grid;
            grid-template-columns: repeat(6, minmax(0, 1fr));
            gap: 0.75rem;
            margin-top: 1rem;
        }
        .ddr-step {
            border: 1px solid rgba(109, 132, 179, 0.22);
            border-radius: 14px;
            padding: 0.85rem 0.8rem;
            background: rgba(15, 23, 42, 0.9);
            min-height: 90px;
        }
        .ddr-step .label {
            font-size: 0.74rem;
            color: #8da2c0;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            margin-bottom: 0.35rem;
        }
        .ddr-step .title {
            color: #f4f7fb;
            font-weight: 600;
            line-height: 1.2;
            font-size: 0.95rem;
        }
        .ddr-tech { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 0.95rem; }
        .ddr-pill {
            border: 1px solid rgba(109, 132, 179, 0.2);
            border-radius: 999px;
            padding: 0.35rem 0.7rem;
            background: rgba(17, 24, 39, 0.88);
            color: #f1f5f9;
            font-size: 0.85rem;
        }
        .ddr-panel {
            border: 1px solid rgba(109, 132, 179, 0.22);
            border-radius: 16px;
            background: rgba(15, 23, 42, 0.88);
            padding: 1rem 1.1rem;
            color: #e5edf7;
            box-shadow: 0 12px 30px rgba(0, 0, 0, 0.18);
        }
        .ddr-panel h3 { margin: 0 0 0.45rem 0; color: #ffffff; font-size: 1.05rem; }
        .ddr-panel p { margin: 0; color: #cbd5e1; }
        .ddr-metric-strip {
            display: grid;
            grid-template-columns: repeat(6, minmax(0, 1fr));
            gap: 0.8rem;
            margin: 1rem 0 0.9rem 0;
        }
        .ddr-metric {
            border: 1px solid rgba(109, 132, 179, 0.22);
            border-radius: 14px;
            background: rgba(17, 24, 39, 0.9);
            padding: 0.85rem 0.9rem;
        }
        .ddr-metric .label { color: #93a4c0; font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.06em; }
        .ddr-metric .value { color: #f8fbff; font-size: 1.25rem; font-weight: 700; margin-top: 0.25rem; }
        .ddr-card {
            border: 1px solid rgba(109, 132, 179, 0.2);
            border-radius: 14px;
            background: rgba(17, 24, 39, 0.88);
            padding: 0.9rem 1rem;
            color: #e5edf7;
        }
        .ddr-card .title { color: #fff; font-weight: 700; margin-bottom: 0.35rem; }
        .ddr-card .meta { color: #9fb0c9; font-size: 0.88rem; margin-bottom: 0.45rem; }
        .ddr-card .body { color: #d7e2f1; line-height: 1.45; }
        .ddr-chip-row { display: flex; flex-wrap: wrap; gap: 0.45rem; margin-top: 0.5rem; }
        .ddr-chip {
            border: 1px solid rgba(109, 132, 179, 0.2);
            border-radius: 999px;
            padding: 0.18rem 0.55rem;
            font-size: 0.76rem;
            color: #d7e2f1;
            background: rgba(15, 23, 42, 0.95);
        }
        .ddr-section-title {
            margin: 1rem 0 0.6rem 0;
            color: #f8fbff;
            font-size: 1.1rem;
            font-weight: 700;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _show_header() -> None:
    st.markdown(
        """
        <div class="ddr-shell">
            <div class="ddr-hero">
                <h1>AI Powered Detailed Diagnostic Report Generator</h1>
                <p>Generate a professional building diagnostic report by combining Inspection Reports and Thermal Imaging using AI.</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="ddr-flow">
            <div class="ddr-step"><div class="label">Workflow</div><div class="title">Upload PDFs</div></div>
            <div class="ddr-step"><div class="label">Workflow</div><div class="title">Extract Text &amp; Images</div></div>
            <div class="ddr-step"><div class="label">Workflow</div><div class="title">Structure Data</div></div>
            <div class="ddr-step"><div class="label">Workflow</div><div class="title">Gemini Analysis</div></div>
            <div class="ddr-step"><div class="label">Workflow</div><div class="title">Generate DDR</div></div>
            <div class="ddr-step"><div class="label">Workflow</div><div class="title">Download Report</div></div>
        </div>
        <div class="ddr-tech">
            <span class="ddr-pill">Python</span>
            <span class="ddr-pill">PDF Tools</span>
            <span class="ddr-pill">Gemini AI</span>
            <span class="ddr-pill">Streamlit</span>
            <span class="ddr-pill">python-docx</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _show_landing_page() -> None:
    st.markdown(
        """
        <div class="ddr-panel">
            <h3>Ready to generate the DDR</h3>
            <p>Upload the two source PDFs and the app will extract text, images, and metadata, combine inspection and thermal evidence, and generate a client-ready DDR.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.info("The intermediate JSON is available under the technical details section after generation.")


def _status_step(message: str, progress, percent: int) -> None:
    progress.progress(percent)
    st.write(message)


def _show_results(
    inspection_json: dict,
    thermal_json: dict,
    ddr_json: dict,
    docx_path: Path,
    extracted_json_path: Path,
    ddr_json_path: Path,
) -> None:
    st.success("DDR report is ready.")

    inspection_image_count = len(inspection_json.get("images", []))
    thermal_image_count = sum(len(r.get("images", [])) for r in thermal_json.get("thermal_records", []))
    thermal_evidence_count = sum(1 for r in thermal_json.get("thermal_records", []) if r.get("evidence_image_ids"))
    summary_items = [
        ("Inspection Pages", inspection_json.get("page_count", 0)),
        ("Thermal Records", thermal_json.get("record_count", 0)),
        ("Areas Detected", len(inspection_json.get("impacted_areas", []))),
        ("Images Extracted", inspection_image_count + thermal_image_count),
        ("DDR Observations", len(ddr_json.get("area_wise_observations", []))),
        ("Status", "Ready"),
    ]
    st.markdown(
        "<div class='ddr-metric-strip'>"
        + "".join(
            f"<div class='ddr-metric'><div class='label'>{label}</div><div class='value'>{value}</div></div>"
            for label, value in summary_items
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ddr-section-title'>Quick Preview</div>", unsafe_allow_html=True)
    left, middle, right = st.columns(3)
    with left:
        st.markdown(
            f"""
            <div class="ddr-card">
                <div class="title">Property Details</div>
                <div class="meta">Filled fields: {sum(1 for v in inspection_json.get('property_details', {}).values() if v not in (None, '', 'Not Available'))}</div>
                <div class="body">Property type: {inspection_json.get('property_details', {}).get('property_type', 'Not Available')}<br/>
                Inspection date: {inspection_json.get('property_details', {}).get('inspection_date_time', 'Not Available')}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with middle:
        st.markdown(
            f"""
            <div class="ddr-card">
                <div class="title">Inspection Summary</div>
                <div class="body">
                    Pages: {inspection_json.get('page_count', 0)}<br/>
                    Areas detected: {len(inspection_json.get('impacted_areas', []))}<br/>
                    Images extracted: {inspection_image_count}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with right:
        st.markdown(
            f"""
            <div class="ddr-card">
                <div class="title">Thermal Summary</div>
                <div class="body">
                    Records: {thermal_json.get('record_count', 0)}<br/>
                    Thermal evidence linked: {thermal_evidence_count}<br/>
                    DDR observations: {len(ddr_json.get('area_wise_observations', []))}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div class='ddr-section-title'>DDR Observations</div>", unsafe_allow_html=True)
    observations = ddr_json.get("area_wise_observations", [])
    if observations:
        for obs in observations:
            left, right = st.columns([1.0, 2.4])
            with left:
                st.markdown(
                    f"""
                    <div class="ddr-card">
                        <div class="title">{obs.get('area_name', 'Not Available')}</div>
                        <div class="meta">Severity: {obs.get('severity', 'Not Available')}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with right:
                source_tags = "".join(f"<span class='ddr-chip'>{item}</span>" for item in (obs.get("source_references", [])[:2]))
                st.markdown(
                    f"""
                    <div class="ddr-card">
                        <div class="body">{obs.get('observation', 'Not Available')}</div>
                        <div class="ddr-chip-row">{source_tags}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
    else:
        st.markdown("<div class='ddr-panel'><h3>DDR Observations</h3><p>Not Available</p></div>", unsafe_allow_html=True)

    download_cols = st.columns(3)
    with download_cols[0]:
        with docx_path.open("rb") as handle:
            st.download_button(
                "Download DDR DOCX",
                data=handle,
                file_name=docx_path.name,
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
            )
    with download_cols[1]:
        with extracted_json_path.open("rb") as handle:
            st.download_button(
                "Download Extracted JSON",
                data=handle,
                file_name=extracted_json_path.name,
                mime="application/json",
                use_container_width=True,
            )
    with download_cols[2]:
        with ddr_json_path.open("rb") as handle:
            st.download_button(
                "Download DDR Content JSON",
                data=handle,
                file_name=ddr_json_path.name,
                mime="application/json",
                use_container_width=True,
            )


def _show_error(exc: Exception) -> None:
    st.error("The report could not be generated right now.")
    with st.expander("Error details"):
        st.write(str(exc))
        st.code("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))


def _tag_document_type(pdf_data: dict, document_type: str) -> None:
    for page in pdf_data.get("pages", []):
        for image in page.get("images", []):
            image["document_type"] = document_type
        if page.get("rendered_page_image"):
            page["rendered_document_type"] = document_type


if __name__ == "__main__":
    main()
