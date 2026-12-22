import io
import os
from google import genai
from google.genai import types
from PIL import Image
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = [
    "pdf",
    "docx",
    "pptx",
    "png",
    "jpg",
    "jpeg",
    "webp",
    "bmp",
    "tiff",
    "tif",
    "txt",
    "md",
    "csv",
]

IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "bmp", "tiff", "tif"}


def _ocr_with_gemini(file_bytes: bytes, mime_type: str, api_key: str) -> str:
    """Uses Gemini multimodal vision to extract text, formulas, and diagrams from images or scanned PDFs."""
    key = api_key or os.environ.get("GEMINI_API_KEY", "")
    if not key:
        return "[Scanned image/PDF detected — enter your Gemini API Key in the sidebar to extract text automatically.]"

    client = genai.Client(api_key=key)
    prompt = (
        "Extract ALL text, syllabus headings, mathematical formulas (in clean LaTeX), "
        "tables, and diagram labels from this document/image accurately. "
        "Preserve the exact structure and bullet hierarchy without summarizing."
    )
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[
            types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(temperature=0.1, max_output_tokens=8192),
    )
    return (response.text or "").strip()


def extract_text_from_any_file(
    file_obj,
    api_key: str = "",
) -> tuple[str, int]:
    """
    Universal extractor for PDF (text + scanned), Word (.docx), PowerPoint (.pptx),
    Images (.png, .jpg, .jpeg, .webp, .bmp, .tiff), and Text (.txt, .md, .csv).
    Returns (extracted_text, unit_count_pages_or_slides).
    """
    file_name = getattr(file_obj, "name", "document.pdf")
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else "pdf"
    raw_bytes = file_obj.getvalue() if hasattr(file_obj, "getvalue") else file_obj.read()

    # 1. PDF (Native text + automatic Gemini Vision OCR fallback for scanned PDFs)
    if ext == "pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages_text = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages_text.append(f"--- Page {idx} ---\n{txt}")
        combined = "\n\n".join(pages_text).strip()
        if len(combined) >= 80:
            return combined, len(reader.pages)
        # Fallback for scanned image-only PDF
        ocr_text = _ocr_with_gemini(raw_bytes, "application/pdf", api_key)
        return ocr_text, len(reader.pages)

    # 2. Word Document (.docx)
    if ext == "docx":
        try:
            import docx
            doc = docx.Document(io.BytesIO(raw_bytes))
            parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                    if any(row_cells):
                        parts.append(" | ".join(row_cells))
            text = "\n".join(parts)
            est_pages = max(1, len(text) // 2500)
            return text, est_pages
        except ImportError:
            return "[Install python-docx (`pip install python-docx`) to read .docx files.]", 1

    # 3. PowerPoint Presentation (.pptx)
    if ext == "pptx":
        try:
            from pptx import Presentation
            prs = Presentation(io.BytesIO(raw_bytes))
            slides_out = []
            for idx, slide in enumerate(prs.slides, start=1):
                slide_lines = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_lines.append(shape.text.strip())
                if slide_lines:
                    slides_out.append(f"--- Slide {idx} ---\n" + "\n".join(slide_lines))
            return "\n\n".join(slides_out), len(prs.slides)
        except ImportError:
            return "[Install python-pptx (`pip install python-pptx`) to read .pptx files.]", 1

    # 4. All Image Types (.png, .jpg, .jpeg, .webp, .bmp, .tiff)
    if ext in IMAGE_EXTENSIONS:
        img = Image.open(io.BytesIO(raw_bytes))
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=92)
        ocr_text = _ocr_with_gemini(buf.getvalue(), "image/jpeg", api_key)
        return ocr_text, 1

    # 5. Plain Text, Markdown, CSV, Code & Other Text-Based Files
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            decoded = raw_bytes.decode(enc)
            est_pages = max(1, len(decoded) // 2500)
            return decoded.strip(), est_pages
        except UnicodeDecodeError:
            continue

    return "", 0


# Backward-compatible alias
def extract_text_from_pdf(file_obj, api_key: str = "") -> tuple[str, int]:
    return extract_text_from_any_file(file_obj, api_key=api_key)