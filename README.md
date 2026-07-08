# UrbanRoof DDR AI

UrbanRoof DDR AI is a Streamlit app that turns an inspection PDF and a thermal images PDF into a client-ready Detailed Diagnostic Report.

## What It Does

- Extracts text, page structure, and images from both PDFs
- Structures the extracted content into JSON
- Uses Gemini for reasoning when an API key is available
- Falls back to a local report generator when Gemini is unavailable
- Builds a polished DOCX DDR for download

## Architecture

```mermaid
flowchart TD
    A[Inspection PDF] --> B[Python PDF Extraction]
    C[Thermal Images PDF] --> B
    B --> D[Structured JSON]
    D --> E[Gemini Reasoning]
    E --> F[DDR JSON]
    F --> G[DOCX Report]
    G --> H[Streamlit Download]
```

## Workflow

1. Upload the inspection report PDF.
2. Upload the thermal images PDF.
3. Python extracts text, page images, and page metadata.
4. The app structures the data into JSON.
5. Gemini analyzes the structured data when configured.
6. The app generates a DDR DOCX file and downloadable JSON artifacts.

## Project Structure

```text
app.py
requirements.txt
README.md
.env.example

ai/
  gemini_service.py
  prompts.py

parsers/
  pdf_parser.py
  inspection_parser.py
  thermal_parser.py

report/
  report_generator.py

utils/
  helpers.py

sample_reports/
uploads/
outputs/
extracted_images/
```

## Features

- Deterministic PDF extraction before AI reasoning
- Structured inspection and thermal parsing
- Missing information handled explicitly with `Not Available`
- Client-friendly DDR output
- Area-wise observations with supporting images
- Severity estimation based on rule-based cues
- Streamlit status updates, progress bar, and download buttons
- Local fallback mode when Gemini is not configured

## Installation

Create a virtual environment:

```bash
python -m venv .venv
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Environment Variables

Create a local `.env` file from the example file:

```bash
copy .env.example .env
```

Set the values:

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-1.5-flash
```

The app automatically loads `.env` through `python-dotenv` when present.
If `.env` is missing, the app creates a starter file with empty Gemini credentials.

Paste your Gemini API key into the `GEMINI_API_KEY` line in `.env`.

## Run Locally

```bash
streamlit run app.py
```

## Outputs

Generated files are saved under `outputs/`:

- `latest_extracted_data.json`
- `latest_ddr_content.json`
- `urbanroof_ddr_<timestamp>.docx`

Extracted images are saved under `extracted_images/`.

## Deployment

### Streamlit Community Cloud

1. Push the repository to GitHub.
2. Create a Streamlit Community Cloud app.
3. Set `app.py` as the entry point.
4. Add `GEMINI_API_KEY` and `GEMINI_MODEL` in secrets if needed.
5. Deploy.

### Render

1. Create a new Web Service.
2. Use `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`.
3. Add the same environment variables in the Render dashboard.

## Interview Talking Points

- Python performs deterministic extraction before any model reasoning.
- Gemini only sees structured JSON, not raw PDFs.
- The app is designed to continue in fallback mode when the API key is missing.
- Area-wise observations are paired with source evidence and supporting images.
- Severity is not hardcoded to one value and is derived from the report content.
- The code stays modular so the extraction, AI, and report layers can evolve independently.

## Limitations

- Image-to-observation matching is conservative and may miss some edge cases.
- Some PDFs with unusual layouts may require parser tuning.
- Final DDR language is still dependent on the quality of the source documents.
- Professional review is still required before repair execution.

## Future Improvements

- Add more precise image-to-area linking heuristics
- Improve thermal anomaly scoring
- Add automated validation for extracted fields
- Support more report templates and document variants
- Add export formats beyond DOCX

## Testing

Basic syntax check:

```bash
python -m compileall app.py parsers ai report utils
```

## Sample Inputs

The repository includes sample PDFs under `sample_reports/` for local smoke testing.
