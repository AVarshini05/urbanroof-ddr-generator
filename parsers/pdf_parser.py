from __future__ import annotations

from pathlib import Path
from typing import Any
from io import BytesIO

from PIL import Image
from pypdf import PdfReader
import pypdfium2 as pdfium

from utils.helpers import clean_text, safe_filename


def extract_pdf(pdf_path: str | Path, image_output_dir: str | Path) -> dict[str, Any]:
    """Extract page-wise text, embedded images, and page renders from a PDF."""
    pdf_path = Path(pdf_path)
    source_key = safe_filename(pdf_path.stem)
    image_output_dir = Path(image_output_dir) / source_key
    image_output_dir.mkdir(parents=True, exist_ok=True)

    reader = PdfReader(str(pdf_path), strict=False)
    pages: list[dict[str, Any]] = []

    for page_index, page in enumerate(reader.pages, start=1):
        text = ""
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            text = f"[Text extraction failed: {exc}]"

        embedded_images = _extract_embedded_images(page, image_output_dir, page_index, source_key)
        pages.append(
            {
                "page_number": page_index,
                "text": clean_text(text),
                "images": embedded_images,
            }
        )

    rendered_pages = _render_pages(pdf_path, image_output_dir)
    for page in pages:
        page_number = page["page_number"]
        page["rendered_page_image"] = rendered_pages.get(page_number)

    return {
        "source_file": pdf_path.name,
        "source_key": source_key,
        "source_path": str(pdf_path),
        "page_count": len(pages),
        "pages": pages,
        "all_text": clean_text("\n\n".join(page["text"] for page in pages)),
        "image_output_dir": str(image_output_dir),
    }


def _extract_embedded_images(page: Any, output_dir: Path, page_number: int, source_key: str) -> list[dict[str, Any]]:
    images: list[dict[str, Any]] = []
    try:
        page_images = list(page.images)
    except Exception:
        page_images = []

    for image_index, image_file_object in enumerate(page_images, start=1):
        extension = _extension_from_name(image_file_object.name)
        image_name = f"page_{page_number:03d}_image_{image_index:02d}{extension}"
        image_path = output_dir / image_name
        try:
            image_path.write_bytes(image_file_object.data)
            width, height = _image_dimensions(image_file_object.data)
            images.append(
                {
                    "image_id": f"{source_key}_page_{page_number}_image_{image_index}",
                    "page": page_number,
                    "path": str(image_path),
                    "filename": image_name,
                    "source": "embedded",
                    "label": f"Photo {image_index}",
                    "width": width,
                    "height": height,
                }
            )
        except Exception:
            continue

    return images


def _render_pages(pdf_path: Path, output_dir: Path) -> dict[int, str]:
    rendered: dict[int, str] = {}
    try:
        document = pdfium.PdfDocument(str(pdf_path))
    except Exception:
        return rendered

    for page_index in range(len(document)):
        page_number = page_index + 1
        output_path = output_dir / f"page_{page_number:03d}_render.png"
        try:
            page = document[page_index]
            bitmap = page.render(scale=1.5)
            pil_image = bitmap.to_pil()
            if pil_image.mode != "RGB":
                pil_image = pil_image.convert("RGB")
            pil_image.save(output_path, "PNG")
            rendered[page_number] = str(output_path)
        except Exception:
            continue

    return rendered


def _image_dimensions(image_bytes: bytes) -> tuple[int | None, int | None]:
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            return image.size
    except Exception:
        return None, None


def _extension_from_name(name: str | None) -> str:
    if not name:
        return ".png"
    suffix = Path(name).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}:
        return suffix
    try:
        Image.EXTENSION
    except Exception:
        pass
    return ".png"
