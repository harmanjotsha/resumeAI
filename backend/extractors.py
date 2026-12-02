from io import BytesIO
from typing import Tuple

import fitz
from docx import Document


SUPPORTED_TYPES = {".pdf", ".docx"}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024


def extract_resume(filename: str, content: bytes) -> str:
    lowered = filename.lower()
    if lowered.endswith(".pdf"):
        if not content.startswith(b"%PDF"):
            raise ValueError("The uploaded file is not a valid PDF.")
        try:
            with fitz.open(stream=content, filetype="pdf") as document:
                text = "\n".join(page.get_text() for page in document)
        except Exception as exc:
            raise ValueError("The PDF could not be read. Please upload a valid PDF.") from exc
    elif lowered.endswith(".docx"):
        try:
            document = Document(BytesIO(content))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
            for table in document.tables:
                text += "\n" + "\n".join(
                    " ".join(cell.text for cell in row.cells) for row in table.rows
                )
        except Exception as exc:
            raise ValueError("The DOCX could not be read. Please upload a valid DOCX.") from exc
    else:
        raise ValueError("Unsupported file type. Upload a PDF or DOCX resume.")

    text = " ".join(text.split())
    if not text:
        raise ValueError("No readable text was found in the resume.")
    return text
