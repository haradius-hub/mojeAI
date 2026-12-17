"""Create downloadable artifacts from assistant responses.

All formats are generated locally by MojeAI; no provider-specific file API is required.
"""
import csv
import io
import json
import os
import re
import uuid
from datetime import datetime
from flask import Blueprint, request, jsonify, send_file
from werkzeug.utils import secure_filename
from config import Config

artifacts_bp = Blueprint("artifacts", __name__)

MAX_ARTIFACT_CHARS = 500_000
FORMATS = {
    "html": (".html", "text/html; charset=utf-8"),
    "md": (".md", "text/markdown; charset=utf-8"),
    "txt": (".txt", "text/plain; charset=utf-8"),
    "json": (".json", "application/json; charset=utf-8"),
    "py": (".py", "text/x-python; charset=utf-8"),
    "js": (".js", "text/javascript; charset=utf-8"),
    "css": (".css", "text/css; charset=utf-8"),
    "csv": (".csv", "text/csv; charset=utf-8"),
    "docx": (".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "odt": (".odt", "application/vnd.oasis.opendocument.text"),
    "ods": (".ods", "application/vnd.oasis.opendocument.spreadsheet"),
    "odp": (".odp", "application/vnd.oasis.opendocument.presentation"),
    "pdf": (".pdf", "application/pdf"),
    "rtf": (".rtf", "application/rtf"),
    "xlsx": (".xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "pptx": (".pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
}

def _unwrap_code_fence(content, fmt=None):
    aliases = {
        "html": {"html", "htm"}, "py": {"python", "py"},
        "js": {"javascript", "js"}, "css": {"css"},
        "json": {"json"}, "csv": {"csv"},
    }
    pattern = re.compile(
        r"(?m)^ {0,3}(\x60{3,})([^\r\n]*)\r?\n([\s\S]*?)\r?\n\1\s*$",
        re.I
    )
    blocks = pattern.findall(content)
    if fmt in aliases:
        for _fence, info, code in blocks:
            language = info.strip().split(None, 1)[0].lower() if info.strip() else ""
            if language in aliases[fmt]:
                return code
    if blocks and content.lstrip().startswith(chr(96) * 3):
        return blocks[0][2]
    return content

def _plain_lines(content):
    return [line.rstrip() for line in content.replace("\r\n", "\n").replace("\r", "\n").split("\n")]

def _write_docx(path, content):
    from docx import Document
    document = Document()
    for line in _plain_lines(content):
        stripped = line.strip()
        if stripped.startswith("# "):
            document.add_heading(stripped[2:], level=1)
        elif stripped.startswith("## "):
            document.add_heading(stripped[3:], level=2)
        elif stripped.startswith("### "):
            document.add_heading(stripped[4:], level=3)
        elif stripped.startswith(("- ", "* ")):
            document.add_paragraph(stripped[2:], style="List Bullet")
        elif re.match(r"^\d+[.)]\s+", stripped):
            document.add_paragraph(re.sub(r"^\d+[.)]\s+", "", stripped), style="List Number")
        elif stripped:
            document.add_paragraph(line)
        else:
            document.add_paragraph("")
    document.save(path)

def _write_odt(path, content):
    from odf.opendocument import OpenDocumentText
    from odf.text import H, P
    from odf.teletype import addTextToElement
    document = OpenDocumentText()
    for line in _plain_lines(content):
        stripped = line.strip()
        if not stripped:
            document.text.addElement(P())
            continue
        if stripped.startswith("#"):
            level = min(6, len(stripped) - len(stripped.lstrip("#")))
            element = H(outlinelevel=max(1, level))
            addTextToElement(element, stripped[level:].strip())
        else:
            element = P()
            addTextToElement(element, line)
        document.text.addElement(element)
    document.save(path)

def _write_pdf(path, content):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import reportlab
    font_candidates = [
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        os.path.join(os.path.dirname(reportlab.__file__), "fonts", "Vera.ttf"),
    ]
    font_name = "Helvetica"
    for font_path in font_candidates:
        if os.path.isfile(font_path):
            try:
                pdfmetrics.registerFont(TTFont("MojeAIUnicode", font_path))
                font_name = "MojeAIUnicode"
                break
            except Exception:
                pass
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from xml.sax.saxutils import escape
    styles = getSampleStyleSheet()
    body = ParagraphStyle("MojeAIBody", parent=styles["BodyText"], fontName=font_name,
                          fontSize=9, leading=13, alignment=TA_LEFT, spaceAfter=5)
    for style_name in ("Heading1", "Heading2"):
        styles[style_name].fontName = font_name
    story = []
    for line in _plain_lines(content):
        stripped = line.strip()
        if not stripped:
            story.append(Spacer(1, 3 * mm))
        else:
            text = escape(stripped)
            if stripped.startswith("# "):
                story.append(Paragraph("<b>" + escape(stripped[2:]) + "</b>", styles["Heading1"]))
            elif stripped.startswith("## "):
                story.append(Paragraph("<b>" + escape(stripped[3:]) + "</b>", styles["Heading2"]))
            else:
                story.append(Paragraph(text.replace("  ", " &nbsp; "), body))
    SimpleDocTemplate(path, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm,
                      topMargin=18*mm, bottomMargin=18*mm).build(story)

def _write_rtf(path, content):
    def esc(text):
        out = []
        for char in text:
            code = ord(char)
            if char == "\\":
                out.append(r"\\")
            elif char in "{}":
                out.append("\\" + char)
            elif code < 128:
                out.append(char)
            else:
                signed = code if code < 32768 else code - 65536
                out.append(r"\u" + str(signed) + "?")
        return "".join(out)

    paragraphs = [esc(line) for line in _plain_lines(content)]
    with open(path, "w", encoding="ascii", newline="") as file:
        file.write(r"{\rtf1\ansi\deff0{\fonttbl{\f0 Arial;}}\f0\fs22 " +
                   r"\par ".join(paragraphs) + "}")
def _write_xlsx(path, content):
    from openpyxl import Workbook
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Výstup"
    for row_index, line in enumerate(_plain_lines(content), start=1):
        values = next(csv.reader([line], delimiter=",")) if "," in line else [line]
        for col_index, value in enumerate(values, start=1):
            sheet.cell(row=row_index, column=col_index, value=value)
    workbook.save(path)

def _write_ods(path, content):
    from odf.opendocument import OpenDocumentSpreadsheet
    from odf.table import Table, TableRow, TableCell
    from odf.text import P
    from odf.teletype import addTextToElement
    document = OpenDocumentSpreadsheet()
    sheet = Table(name="Výstup")
    for line in _plain_lines(content):
        row = TableRow()
        values = next(csv.reader([line], delimiter=",")) if "," in line else [line]
        for value in values:
            cell = TableCell()
            paragraph = P()
            addTextToElement(paragraph, value)
            cell.addElement(paragraph)
            row.addElement(cell)
        sheet.addElement(row)
    document.spreadsheet.addElement(sheet)
    document.save(path)

def _write_odp(path, content):
    from odf.opendocument import OpenDocumentPresentation
    from odf.draw import Page, Frame, TextBox
    from odf.text import P
    from odf.teletype import addTextToElement
    document = OpenDocumentPresentation()
    page = Page(name="Snímek 1", masterpagename="Default")
    frame = Frame(name="Obsah", anchortype="paragraph", x="1cm", y="1cm", width="24cm", height="16cm")
    textbox = TextBox()
    for line in _plain_lines(content):
        paragraph = P()
        addTextToElement(paragraph, line)
        textbox.addElement(paragraph)
    frame.addElement(textbox)
    page.addElement(frame)
    document.presentation.addElement(page)
    document.save(path)

def _write_pptx(path, content):
    from pptx import Presentation
    from pptx.util import Inches, Pt
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "Výstup MojeAI"
    body = slide.placeholders[1].text_frame
    body.clear()
    for line in _plain_lines(content):
        paragraph = body.add_paragraph()
        paragraph.text = line
        paragraph.font.size = Pt(16)
    presentation.save(path)

def _write_artifact(path, fmt, content):
    if fmt == "docx":
        return _write_docx(path, content)
    if fmt == "odt":
        return _write_odt(path, content)
    if fmt == "ods":
        return _write_ods(path, content)
    if fmt == "odp":
        return _write_odp(path, content)
    if fmt == "pdf":
        return _write_pdf(path, content)
    if fmt == "rtf":
        return _write_rtf(path, content)
    if fmt == "xlsx":
        return _write_xlsx(path, content)
    if fmt == "pptx":
        return _write_pptx(path, content)
    if fmt == "html" and not re.search(r"<(?:!doctype|html|head|body|main|article|section|div|h[1-6]|p|table|script|style)\b", content, re.I):
        from html import escape as html_escape
        content = ("<!doctype html>\n<html lang=\"cs\">\n<head><meta charset=\"utf-8\">"
                   "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                   "<title>Výstup MojeAI</title></head>\n<body><pre>"
                   + html_escape(content) + "</pre></body></html>")
    with open(path, "w", encoding="utf-8", newline="") as file:
        file.write(content)

class ArtifactError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def create_artifact_file(content, fmt, requested_name="mojeai-vystup"):
    """Create one managed downloadable artifact and return its public metadata."""
    if not isinstance(content, str) or not content.strip():
        raise ArtifactError("Obsah souboru nesmí být prázdný.")
    if len(content) > MAX_ARTIFACT_CHARS:
        raise ArtifactError("Výstup překračuje limit 500 000 znaků.", 413)
    if not isinstance(fmt, str) or fmt.lower() not in FORMATS:
        raise ArtifactError("Nepodporovaný výstupní formát.")
    fmt = fmt.lower()
    content = _unwrap_code_fence(content, fmt)
    extension, mime_type = FORMATS[fmt]
    if not isinstance(requested_name, str):
        requested_name = "mojeai-vystup"
    base = os.path.splitext(secure_filename(requested_name) or "mojeai-vystup")[0][:100]
    artifact_id = uuid.uuid4().hex
    directory = os.path.join(Config.DATA_DIR, "artifacts")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, artifact_id + extension)
    try:
        _write_artifact(path, fmt, content)
    except ImportError as exc:
        if os.path.exists(path):
            os.remove(path)
        raise ArtifactError(f"Chybí knihovna pro formát {fmt}: {exc}", 503) from exc
    except Exception as exc:
        if os.path.exists(path):
            os.remove(path)
        raise ArtifactError(
            f"Soubor se nepodařilo vytvořit ({type(exc).__name__})."
        ) from exc
    return {
        "status": "ok",
        "artifact_id": artifact_id,
        "filename": base + extension,
        "download_url": f"/api/artifacts/{artifact_id}",
        "storage_path": f"artifacts/{artifact_id}{extension}",
        "mime_type": mime_type,
        "size_bytes": os.path.getsize(path),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }


@artifacts_bp.route("/api/artifacts", methods=["POST"])
def create_artifact():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "Očekávána JSON data."}), 400
    try:
        result = create_artifact_file(
            data.get("content"), data.get("format"), data.get("filename", "mojeai-vystup")
        )
    except ArtifactError as exc:
        return jsonify({"status": "error", "message": str(exc)}), exc.status_code
    return jsonify({key: value for key, value in result.items() if key != "storage_path"})

@artifacts_bp.route("/api/artifacts/<artifact_id>", methods=["GET"])
def download_artifact(artifact_id):
    if not re.fullmatch(r"[a-f0-9]{32}", artifact_id or ""):
        return jsonify({"status": "error", "message": "Neplatné ID souboru."}), 400
    directory = os.path.join(Config.DATA_DIR, "artifacts")
    for extension, mime_type in FORMATS.values():
        path = os.path.join(directory, artifact_id + extension)
        if os.path.isfile(path):
            requested_name = request.args.get("name", "mojeai-vystup" + extension)
            safe_name = secure_filename(requested_name) or ("mojeai-vystup" + extension)
            if not safe_name.lower().endswith(extension):
                safe_name += extension
            return send_file(path, as_attachment=True,
                             download_name=safe_name,
                             mimetype=mime_type, max_age=0)
    return jsonify({"status": "error", "message": "Soubor nebyl nalezen."}), 404
