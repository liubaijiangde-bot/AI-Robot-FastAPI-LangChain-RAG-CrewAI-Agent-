# -*- coding: utf-8 -*-
"""文档解析：PDF / Word(含表格) / Markdown / 纯文本 / CSV / JSON / HTML -> 结构化纯文本。
延迟导入第三方库：未安装 pypdf / python-docx / pdfplumber 时仅对应能力降级，不影响其余格式。
"""
import csv
import io
import json
from html.parser import HTMLParser
from pathlib import Path
from typing import List

SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".md", ".txt", ".markdown", ".csv", ".json", ".html", ".htm")


def _rows_to_markdown_table(rows: List[List[str]]) -> str:
    """将二维单元格列表渲染为 Markdown 表格，便于 RAG 分块与语义检索。"""
    cleaned = [[(c or "").replace("\n", " ").strip() for c in row] for row in rows if any((c or "").strip() for c in row)]
    if not cleaned:
        return ""
    col_count = max(len(r) for r in cleaned)
    padded = [r + [""] * (col_count - len(r)) for r in cleaned]
    header = "| " + " | ".join(padded[0]) + " |"
    sep = "| " + " | ".join(["---"] * col_count) + " |"
    body = ["| " + " | ".join(r) + " |" for r in padded[1:]]
    return "\n".join([header, sep, *body])


def parse_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(path)
    if suffix == ".docx":
        return _parse_docx(path)
    if suffix in (".md", ".txt", ".markdown"):
        return path.read_text(encoding="utf-8-sig", errors="ignore")
    if suffix == ".csv":
        return _parse_csv(path)
    if suffix == ".json":
        return _parse_json(path)
    if suffix in (".html", ".htm"):
        return _parse_html(path)
    raise ValueError(f"暂不支持的文件类型: {suffix}（支持 {'/'.join(e.lstrip('.') for e in SUPPORTED_EXTENSIONS)}）")


def _parse_pdf(path: Path) -> str:
    """优先使用 pdfplumber 提取文本与表格，未安装时降级 pypdf 并保留页码标记。"""
    try:
        import pdfplumber  # 可选依赖
        parts: List[str] = []
        with pdfplumber.open(str(path)) as pdf:
            for idx, page in enumerate(pdf.pages, 1):
                page_parts: List[str] = []
                text = (page.extract_text() or "").strip()
                if text:
                    page_parts.append(text)
                for table in page.extract_tables() or []:
                    md = _rows_to_markdown_table(table)
                    if md:
                        page_parts.append(md)
                if page_parts:
                    parts.append(f"[Page {idx}]\n" + "\n\n".join(page_parts))
        if parts:
            return "\n\n".join(parts)
    except ImportError:
        pass
    except Exception:
        pass

    from pypdf import PdfReader  # 延迟导入
    reader = PdfReader(str(path))
    pages = []
    for idx, page in enumerate(reader.pages, 1):
        txt = (page.extract_text() or "").strip()
        if txt:
            pages.append(f"[Page {idx}]\n{txt}")
    return "\n\n".join(pages)


def _parse_docx(path: Path) -> str:
    """按文档原始顺序解析段落与表格（表格转为 Markdown），避免丢失表格数据。"""
    from docx import Document  # 延迟导入
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    blocks: List[str] = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = Paragraph(child, doc).text.strip()
            if text:
                blocks.append(text)
        elif tag == "tbl":
            tbl = Table(child, doc)
            rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
            md = _rows_to_markdown_table(rows)
            if md:
                blocks.append(md)
    return "\n\n".join(blocks)


def _parse_csv(path: Path) -> str:
    raw = path.read_text(encoding="utf-8-sig", errors="ignore")
    reader = csv.reader(io.StringIO(raw))
    rows = list(reader)
    return _rows_to_markdown_table(rows)


def _parse_json(path: Path) -> str:
    raw = path.read_text(encoding="utf-8-sig", errors="ignore")
    data = json.loads(raw)
    return json.dumps(data, ensure_ascii=False, indent=2)


class _TextHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self.chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = False
        elif tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"):
            self.chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            text = data.strip()
            if text:
                self.chunks.append(text + " ")


def _parse_html(path: Path) -> str:
    raw = path.read_text(encoding="utf-8-sig", errors="ignore")
    parser = _TextHTMLParser()
    parser.feed(raw)
    lines = [line.strip() for line in "".join(parser.chunks).splitlines() if line.strip()]
    return "\n".join(lines)
