from app.services.knowledge.ingestion.docling_document import parse_document


def test_wrapped_paragraph_preserves_all_provenance_pages():
    doc = {
        "body": {"children": [{"$ref": "#/texts/0"}]},
        "texts": [{"label": "text", "text": "A paragraph continued across a page break.",
                   "prov": [{"page_no": 35}, {"page_no": 36}]}],
    }
    (span,) = parse_document(doc)
    assert (span.page_start, span.page_end) == (35, 36)


def test_skipped_index_pages_are_not_cited_as_body_text():
    doc = {
        "body": {"children": [{"$ref": "#/texts/0"}, {"$ref": "#/texts/1"}]},
        "texts": [{"label": "section_header", "text": "Contents", "prov": [{"page_no": 3}]},
                  {"label": "text", "text": "First paragraph.", "prov": [{"page_no": 13}]}],
    }
    spans = parse_document(doc)
    assert [(s.page_start, s.page_end) for s in spans] == [(3, 3), (13, 13)]


def test_table_with_rejected_structure_keeps_its_text_and_one_caption():
    doc = {
        "body": {"children": [{"$ref": "#/tables/0"}]},
        "tables": [{"label": "table", "data": {"grid": []}, "prov": [{"page_no": 4}],
                    "captions": [{"$ref": "#/texts/0"}],
                    "children": [{"$ref": "#/texts/0"}, {"$ref": "#/texts/1"}]}],
        "texts": [{"label": "caption", "text": "Settings", "prov": [{"page_no": 4}]},
                  {"label": "text", "text": "First field and description.", "prov": [{"page_no": 4}]}],
    }
    rendered = " ".join(s.span.text for s in parse_document(doc))
    assert rendered.count("Settings") == 1
    assert "First field and description." in rendered


def test_cells_without_offsets_are_distinct_even_when_grid_is_missing():
    cells = [{"text": "First field"}, {"text": "Second field"}]
    for data in ({"grid": [cells]}, {"table_cells": cells}):
        doc = {
            "body": {"children": [{"$ref": "#/tables/0"}]},
            "tables": [{"label": "table", "data": data}],
        }
        (span,) = parse_document(doc)
        assert span.span.text.index("First field") < span.span.text.index("Second field")
