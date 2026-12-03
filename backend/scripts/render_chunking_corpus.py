"""Render the frozen chunking corpus (golden/chunking_corpus.json) as PDF, DOCX and PPTX test fixtures.

    PYTHONPATH=<site with reportlab, python-docx, python-pptx> .venv/bin/python scripts/render_chunking_corpus.py

The renderers are tools of this script only, not product dependencies. Output: tests/fixtures/knowledge_chunking.
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[1]
CORPUS = BACKEND / "app/services/knowledge/eval/golden/chunking_corpus.json"
OUT = BACKEND / "tests/fixtures/knowledge_chunking"
# Fixed metadata dates keep re-rendered files comparable.
FIXED_DATE = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)


def _pdf(document: dict[str, Any], path: Path, columns: int) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import BaseDocTemplate, Frame, ListFlowable, PageTemplate, Paragraph, Spacer, Table

    styles = getSampleStyleSheet()
    margin, gap = 2 * cm, 0.8 * cm
    width = (A4[0] - 2 * margin - (columns - 1) * gap) / columns
    frames = [Frame(margin + index * (width + gap), margin, width, A4[1] - 2 * margin) for index in range(columns)]
    template = BaseDocTemplate(str(path), pagesize=A4, title=document["title"], invariant=1)
    template.addPageTemplates([PageTemplate(frames=frames)])
    story: list[Any] = [Paragraph(document["title"], styles["Title"])]
    for section in document["sections"]:
        story.append(Paragraph(section["heading"], styles["Heading2"]))
        for block in section["blocks"]:
            if block["kind"] == "p":
                story.append(Paragraph(block["text"], styles["BodyText"]))
            elif block["kind"] == "paragraphs":
                story.extend(Paragraph(text, styles["BodyText"]) for text in block["texts"])
            elif block["kind"] == "list":
                story.append(ListFlowable([Paragraph(item, styles["BodyText"]) for item in block["items"]],
                                          bulletType="bullet"))
            else:
                cells = [[Paragraph(cell, styles["BodyText"]) for cell in row] for row in [block["header"],
                                                                                           *block["rows"]]]
                story.append(Table(cells, colWidths=[width / len(block["header"])] * len(block["header"]),
                                   style=[("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
            story.append(Spacer(1, 0.2 * cm))
    template.build(story)


def _docx(document: dict[str, Any], path: Path) -> None:
    from docx import Document

    word = Document()
    word.core_properties.title = document["title"]
    word.core_properties.created = word.core_properties.modified = FIXED_DATE
    word.add_heading(document["title"], level=0)
    for section in document["sections"]:
        word.add_heading(section["heading"], level=1)
        for block in section["blocks"]:
            if block["kind"] == "p":
                word.add_paragraph(block["text"])
            elif block["kind"] == "paragraphs":
                for text in block["texts"]:
                    word.add_paragraph(text)
            elif block["kind"] == "list":
                for item in block["items"]:
                    word.add_paragraph(item, style="List Bullet")
            else:
                rows = [block["header"], *block["rows"]]
                table = word.add_table(rows=len(rows), cols=len(block["header"]))
                table.style = "Table Grid"
                for row_cells, values in zip(table.rows, rows, strict=True):
                    for cell, value in zip(row_cells.cells, values, strict=True):
                        cell.text = value
    word.save(str(path))


def _pptx(document: dict[str, Any], path: Path) -> None:
    from pptx import Presentation
    from pptx.util import Cm

    deck = Presentation()
    deck.core_properties.title = document["title"]
    deck.core_properties.created = deck.core_properties.modified = FIXED_DATE
    deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = document["title"]
    for section in document["sections"]:
        slide = deck.slides.add_slide(deck.slide_layouts[5 if section["blocks"][0]["kind"] == "table" else 1])
        slide.shapes.title.text = section["heading"]
        for block in section["blocks"]:
            if block["kind"] == "table":
                rows = [block["header"], *block["rows"]]
                shape = slide.shapes.add_table(len(rows), len(block["header"]), Cm(2), Cm(5), Cm(20), Cm(6))
                for row_index, values in enumerate(rows):
                    for column, value in enumerate(values):
                        shape.table.cell(row_index, column).text = value
            else:
                body = slide.placeholders[1].text_frame
                lines = block.get("items") or block.get("texts") or [block["text"]]
                body.text = lines[0]
                for line in lines[1:]:
                    body.add_paragraph().text = line
    deck.save(str(path))


def main() -> int:
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    extensions = {"pdf": "pdf", "pdf2col": "pdf", "docx": "docx", "pptx": "pptx"}
    for document in corpus["documents"]:
        path = OUT / f"{document['key']}.{extensions[document['format']]}"
        if document["format"] in ("pdf", "pdf2col"):
            _pdf(document, path, 2 if document["format"] == "pdf2col" else 1)
        elif document["format"] == "docx":
            _docx(document, path)
        else:
            _pptx(document, path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
