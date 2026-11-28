from app.rag.catalog import read_catalog, read_header


def test_title_and_link_come_from_the_header():
    text = "# Κώδικας ΦΠΑ (ν. 5144/2024), Απρίλιος 2026\n\nΠηγή: https://www.aade.gr/x.pdf\nΚείμενο...\n"
    assert read_header(text) == {
        "title": "Κώδικας ΦΠΑ (ν. 5144/2024), Απρίλιος 2026",
        "url": "https://www.aade.gr/x.pdf",
    }


def test_a_document_without_header_has_no_entry_fields(tmp_path):
    (tmp_path / "notes.md").write_text("just text", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"x")
    assert read_catalog(tmp_path) == {"notes.md": {}}
