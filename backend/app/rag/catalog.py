"""The title and the official link of each document, read from the document's own header.

The source texts start with "# <title>" and a line "Πηγή: <url>" (see scripts/extract_sources.py), so the
answer can show "Κώδικας ΦΠΑ (ν. 5144/2024), ενοποιημένο κείμενο ΑΑΔΕ, Απρίλιος 2026" with a link to the
official PDF, instead of a file name. Which version of a law an answer comes from matters in tax.
"""

import re
from pathlib import Path

SUPPORTED_TEXT = {".txt", ".md"}  # PDFs have no such header


def read_header(text: str) -> dict:
    head = text[:3000]
    title = re.search(r"^# (.+)$", head, re.M)
    url = re.search(r"^Πηγή: (https?://\S+)", head, re.M)
    info = {}
    if title:
        info["title"] = title.group(1).strip()
    if url:
        info["url"] = url.group(1)
    return info


def read_catalog(folder: Path) -> dict[str, dict]:
    """{file name: {"title": ..., "url": ...}} for the text documents of the knowledge folder"""
    if not folder.is_dir():
        return {}
    catalog = {}
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in SUPPORTED_TEXT:
            with path.open(encoding="utf-8", errors="replace") as f:
                catalog[path.name] = read_header(f.read(3000))
    return catalog
