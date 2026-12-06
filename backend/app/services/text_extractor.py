from pathlib import Path
from zipfile import ZipFile

from pypdf import PdfReader
from docx import Document


SUPPORTED = {".pdf", ".docx", ".txt"}

MAX_PDF_PAGES = 200
MAX_PDF_STREAM_BYTES = 8 * 1024 * 1024
MAX_DOCX_BYTES = 64 * 1024 * 1024
MAX_DOCX_ENTRY_BYTES = 16 * 1024 * 1024
MAX_DOCX_ENTRIES = 2000
MAX_TEXT_CHARS = 1_000_000


class InvalidDocument(ValueError):
    pass


# ==========================================
# LIMIT EXTRACTED TEXT SIZE
# ==========================================

def _join_parts(parts, separator):

    collected = []
    total = 0

    for part in parts:

        total += len(part)

        if collected:
            total += len(separator)

        if total > MAX_TEXT_CHARS:

            raise InvalidDocument(
                "Extracted document text is too large."
            )

        collected.append(part)

    return separator.join(collected)


# ==========================================
# SECURE PDF EXTRACTION
# ==========================================

def _pdf_text(path):

    with path.open("rb") as stream:

        if not stream.read(1024).lstrip().startswith(b"%PDF-"):

            raise InvalidDocument(
                "Invalid PDF file."
            )

        stream.seek(0)

        reader = PdfReader(stream)

        if reader.is_encrypted:

            raise InvalidDocument(
                "Password-protected PDFs are not supported."
            )

        if len(reader.pages) > MAX_PDF_PAGES:

            raise InvalidDocument(
                "PDF exceeds the 200-page limit."
            )

        def pages():

            for page in reader.pages:

                contents = page.get_contents()

                if contents is not None:

                    if len(contents.get_data()) > MAX_PDF_STREAM_BYTES:

                        raise InvalidDocument(
                            "PDF page is too complex to process."
                        )

                yield page.extract_text() or ""

        return _join_parts(pages(), "\n\n")


# ==========================================
# SECURE DOCX EXTRACTION
# ==========================================

def _docx_text(path):

    with ZipFile(path) as archive:

        entries = archive.infolist()

        if len(entries) > MAX_DOCX_ENTRIES:

            raise InvalidDocument(
                "DOCX contains too many internal files."
            )

        names = [
            entry.filename for entry in entries
        ]

        if len(names) != len(set(names)):

            raise InvalidDocument(
                "DOCX contains duplicate internal files."
            )

        if not {
            "[Content_Types].xml",
            "word/document.xml"
        }.issubset(names):

            raise InvalidDocument(
                "Invalid DOCX document."
            )

        total = 0

        for entry in entries:

            total += entry.file_size

            if entry.flag_bits & 1:

                raise InvalidDocument(
                    "Encrypted DOCX files are not supported."
                )

            if (
                entry.file_size > MAX_DOCX_ENTRY_BYTES
                or total > MAX_DOCX_BYTES
            ):

                raise InvalidDocument(
                    "DOCX exceeds the decompression limit."
                )

            if entry.filename.lower().endswith(
                "vbaproject.bin"
            ):

                raise InvalidDocument(
                    "Macro-enabled documents are not supported."
                )

    doc = Document(path)

    def parts():

        for paragraph in doc.paragraphs:

            if paragraph.text.strip():
                yield paragraph.text

        for table in doc.tables:

            for row in table.rows:

                yield " | ".join(
                    cell.text for cell in row.cells
                )

    return _join_parts(parts(), "\n")


# ==========================================
# SECURE TXT EXTRACTION
# ==========================================

def _txt_text(path):

    try:

        with path.open(
            "r",
            encoding="utf-8-sig"
        ) as stream:

            text = stream.read(
                MAX_TEXT_CHARS + 1
            )

    except UnicodeError:

        raise InvalidDocument(
            "TXT files must use UTF-8 encoding."
        ) from None

    if len(text) > MAX_TEXT_CHARS:

        raise InvalidDocument(
            "Extracted document text is too large."
        )

    if any(
        ord(char) < 32
        and char not in "\n\r\t\f"
        for char in text
    ):

        raise InvalidDocument(
            "TXT contains unsupported binary content."
        )

    return text


# ==========================================
# MAIN EXTRACTION FUNCTION
# ==========================================

def extract_text(path):

    path = Path(path)

    ext = path.suffix.lower()

    if ext not in SUPPORTED:

        raise InvalidDocument(
            "Unsupported file type. Upload PDF, DOCX, or TXT."
        )

    try:

        if ext == ".pdf":

            text = _pdf_text(path)

        elif ext == ".docx":

            text = _docx_text(path)

        else:

            text = _txt_text(path)

    except InvalidDocument:

        raise

    except Exception:

        raise InvalidDocument(
            "Invalid or unreadable document."
        ) from None

    if not text.strip():

        raise InvalidDocument(
            "No selectable text was extracted. "
            "Scanned PDFs need OCR support."
        )

    return text.strip()