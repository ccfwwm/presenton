import csv
import io
import os
import re
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree

from python_calamine import CalamineError, CalamineWorkbook, PasswordError, SheetTypeEnum, SheetVisibleEnum


class OfficeDocumentError(Exception):
    pass


class _DamagedDocumentError(OfficeDocumentError):
    pass


_DOCX_EXTENSIONS = {".docx", ".docm"}
_PPTX_EXTENSIONS = {".pptx", ".pptm"}
_WORKBOOK_EXTENSIONS = {".xlsx", ".xlsm", ".xls", ".ods"}
_ODF_EXTENSIONS = {".odt", ".odp"}
_TEXT_EXTENSIONS = {".csv", ".tsv"}
_UNSUPPORTED_LEGACY_EXTENSIONS = {".doc", ".ppt", ".rtf"}
_LEGACY_FORMAT_HINTS = {
    ".doc": ("an old Word .doc file", ".docx"),
    ".ppt": ("an old PowerPoint .ppt file", ".pptx"),
    ".rtf": ("an RTF file", ".docx"),
}
_FILE_TYPE_LABELS = {
    ".pdf": "PDF",
    ".docx": "Word document",
    ".docm": "Word document",
    ".pptx": "PowerPoint presentation",
    ".pptm": "PowerPoint presentation",
    ".xls": "Excel spreadsheet",
    ".xlsx": "Excel spreadsheet",
    ".xlsm": "Excel spreadsheet",
    ".odt": "OpenDocument text file",
    ".odp": "OpenDocument presentation",
    ".ods": "OpenDocument spreadsheet",
    ".jpg": "JPEG image",
    ".jpeg": "JPEG image",
    ".png": "PNG image",
    ".gif": "GIF image",
    ".bmp": "BMP image",
    ".tif": "TIFF image",
    ".tiff": "TIFF image",
    ".webp": "WebP image",
}
# Errors that zipfile/ElementTree raise for archives that are damaged or are
# not really OOXML/OpenDocument files. zipfile raises NotImplementedError for
# corrupted version/compression headers.
_DAMAGED_ARCHIVE_ERRORS = (
    zipfile.BadZipFile,
    zlib.error,
    EOFError,
    NotImplementedError,
    ElementTree.ParseError,
)


def unreadable_document_message(file_path: str) -> str:
    """User-facing message for an upload that is damaged or not the type its extension claims."""
    extension = Path(file_path).suffix.lower()
    label = _FILE_TYPE_LABELS.get(extension, f"{extension} file" if extension else "document")
    return (
        f"Couldn't read {os.path.basename(file_path)}: the file is damaged "
        f"or isn't a valid {label}."
    )


def _natural_key(value: str) -> list[object]:
    return [
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", value)
    ]


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _read_xml(archive: zipfile.ZipFile, member: str) -> ElementTree.Element:
    try:
        return ElementTree.fromstring(archive.read(member))
    except KeyError as exc:
        raise _DamagedDocumentError(f"Missing {member}") from exc


def _text_nodes(root: ElementTree.Element) -> list[str]:
    return [
        value
        for element in root.iter()
        if _local_name(element.tag) == "t"
        and (value := (element.text or "").strip())
    ]


def _extract_docx(archive: zipfile.ZipFile) -> str:
    root = _read_xml(archive, "word/document.xml")
    paragraphs: list[str] = []
    for paragraph in root.iter():
        if _local_name(paragraph.tag) != "p":
            continue
        text = " ".join(_text_nodes(paragraph))
        if text:
            paragraphs.append(text)
    return "\n".join(paragraphs)


def _extract_pptx(archive: zipfile.ZipFile) -> str:
    slide_members = sorted(
        (
            name
            for name in archive.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        ),
        key=_natural_key,
    )
    slides = [" ".join(_text_nodes(_read_xml(archive, member))) for member in slide_members]
    return "\n\n".join(slide for slide in slides if slide)


def _extract_workbook(file_path: str) -> str:
    sheets = []
    try:
        with CalamineWorkbook.from_path(file_path) as workbook:
            for info in workbook.sheets_metadata:
                if info.typ != SheetTypeEnum.WorkSheet or info.visible != SheetVisibleEnum.Visible:
                    continue
                sheet = workbook.get_sheet_by_name(info.name)
                if not sheet.height:
                    continue
                output = io.StringIO()
                writer = csv.writer(output, delimiter="\t", lineterminator="\n")
                for row in sheet.iter_rows():
                    if any(value != "" for value in row):
                        writer.writerow(row)
                if output.tell():
                    body = output.getvalue().rstrip("\n")
                    sheets.append(f"## {info.name}\n{body}")
    except PasswordError as exc:
        raise OfficeDocumentError(f"{Path(file_path).name} 已加密，请解除密码后上传。") from exc
    except CalamineError as exc:
        raise OfficeDocumentError(unreadable_document_message(file_path)) from exc
    if not sheets:
        raise OfficeDocumentError(f"{Path(file_path).name} 没有可读取的可见工作表。")
    return "\n\n".join(sheets)


def _extract_odf(archive: zipfile.ZipFile) -> str:
    root = _read_xml(archive, "content.xml")
    values = [
        " ".join(text.strip() for text in element.itertext() if text.strip())
        for element in root.iter()
        if _local_name(element.tag) in {"p", "h"}
    ]
    return "\n".join(value for value in values if value)


def extract_office_document_text(file_path: str) -> str:
    extension = Path(file_path).suffix.lower()
    if extension in _TEXT_EXTENSIONS:
        data = Path(file_path).read_bytes()
        try:
            if data.startswith((b"\xff\xfe", b"\xfe\xff")):
                return data.decode("utf-16")
            try:
                return data.decode("utf-8-sig")
            except UnicodeDecodeError:
                return data.decode("gb18030")
        except UnicodeDecodeError as exc:
            raise OfficeDocumentError(f"{Path(file_path).name} 请另存为 UTF-8 后上传。") from exc

    if extension in _WORKBOOK_EXTENSIONS:
        return _extract_workbook(file_path)

    if extension in _UNSUPPORTED_LEGACY_EXTENSIONS:
        description, modern_extension = _LEGACY_FORMAT_HINTS[extension]
        raise OfficeDocumentError(
            f"{os.path.basename(file_path)} is {description}, which isn't supported. "
            f"Save it as {modern_extension} (or PDF) and upload it again."
        )

    try:
        with zipfile.ZipFile(file_path) as archive:
            if extension in _DOCX_EXTENSIONS:
                return _extract_docx(archive)
            if extension in _PPTX_EXTENSIONS:
                return _extract_pptx(archive)
            if extension in _ODF_EXTENSIONS:
                return _extract_odf(archive)
    except (_DamagedDocumentError, *_DAMAGED_ARCHIVE_ERRORS) as exc:
        raise OfficeDocumentError(unreadable_document_message(file_path)) from exc

    raise OfficeDocumentError(f"Unsupported office document format: {extension}")
