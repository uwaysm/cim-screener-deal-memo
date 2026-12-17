"""Read local documents without sending their contents to a service."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import pdfplumber
from pdfminer.pdfexceptions import PDFException


@dataclass(frozen=True)
class Page:
    number: int
    text: str


def read_pages(name: str, data: bytes) -> list[Page]:
    """Preserve PDF page indices, including any blank pages."""
    extension = Path(name).suffix.lower()
    if extension == ".pdf":
        try:
            with pdfplumber.open(BytesIO(data)) as document:
                pages = [
                    Page(i, page.extract_text() or "")
                    for i, page in enumerate(document.pages, 1)
                ]
        except (PDFException, pdfplumber.utils.exceptions.PdfminerException) as exc:
            raise ValueError(
                "Cannot read this PDF. Check for encryption or damage."
            ) from exc
    elif extension in {".txt", ".md"}:
        pages = [
            Page(i, text)
            for i, text in enumerate(data.decode("utf-8-sig").split("\f"), 1)
        ]
    else:
        raise ValueError("Select a PDF, Markdown or text document.")
    if not any(page.text.strip() for page in pages):
        raise ValueError("No readable text. Scanned PDFs need OCR before screening.")
    return pages
