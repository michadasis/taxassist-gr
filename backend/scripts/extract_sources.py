"""Turns the official PDFs listed in SOURCES into clean text files in data/knowledge.

    python scripts/extract_sources.py <folder with the downloaded PDFs>

PDF text comes out with a line break at the end of every printed line, so sentences are cut in
the middle. We join lines back into paragraphs and keep breaks only where a new paragraph or article
starts, so the chunker can cut at real borders. Each file starts with its title and source.
"""

import re
import sys
from pathlib import Path

from pypdf import PdfReader

OUT = Path(__file__).resolve().parent.parent / "data" / "knowledge"

# file name in the download folder -> (output name, title, source URL)
SOURCES = {
    "n5219_2025.pdf": (
        "kodikas-forologias-periousias-n5219-2025.txt",
        "Κώδικας Φορολογίας Περιουσίας (ν. 5219/2025): περιουσιολόγιο, ΕΝΦΙΑ, κληρονομιές, δωρεές, γονικές παροχές, "
        "μεταβίβαση ακινήτων. Κείμενο ΦΕΚ Α' 130/18.07.2025",
        "https://www.aade.gr/sites/default/files/2025-07/%CE%9D5219_2025.pdf",
    ),
    "kede_fek190a_2022.pdf": (
        "kodikas-eispraxis-dimosion-esodon-n4978-2022.txt",
        "Κώδικας Είσπραξης Δημοσίων Εσόδων - ΚΕΔΕ (ν. 4978/2022): είσπραξη οφειλών, κατασχέσεις, προσαυξήσεις, "
        "συμψηφισμός. Αρχικό κείμενο ΦΕΚ Α' 190/07.10.2022 (μπορεί να έχει τροποποιηθεί)",
        "https://www.efka.gov.gr/sites/default/files/2023-06/%CE%A6%CE%95%CE%9A%202022Tefxos%20A00190.pdf",
    ),
    "kfe_minfin_5264.pdf": (
        "kodikas-forologias-eisodimatos-n4172-2013.txt",
        "Κώδικας Φορολογίας Εισοδήματος (ν. 4172/2013), διοικητική κωδικοποίηση ΥΠΕΘΟΟ μέχρι τον ν. 5264/2025",
        "https://minfin.gov.gr/wp-content/uploads/2026/04/ΚΩΔΙΚΟΠΟΙΗΣΗ-ΤΟΥ-ΚΩΔΙΚΑ-ΦΟΡΟΛΟΓΙΑΣ-ΕΙΣΟΔΗΜΑΤΟΣ-ΜΕΧΡΙ-ΤΟ-Ν-5264-2025.pdf",
    ),
    "n.5144_2024.pdf": (
        "kodikas-fpa-n5144-2024.txt",
        "Κώδικας Φόρου Προστιθέμενης Αξίας (ν. 5144/2024), ενοποιημένο κείμενο ΑΑΔΕ, Απρίλιος 2026",
        "https://www.aade.gr/sites/default/files/2026-04/n.5144_2024.pdf",
    ),
    "e_2088_2023_ada.pdf": (
        "kodikas-forologikis-diadikasias-e2088-2023.txt",
        "Κώδικας Φορολογικής Διαδικασίας (ν. 4987/2022), κοινοποίηση ΑΑΔΕ Ε.2088/28.12.2023",
        "https://aade.gr/sites/default/files/2023-12/e_2088_2023_ada.pdf",
    ),
    "faqs_e1_2026.pdf": (
        "aade-faq-e1-2026.txt",
        "ΑΑΔΕ: Συχνές ερωτήσεις και απαντήσεις για τη δήλωση φορολογίας εισοδήματος (Ε1), 16 Μαρτίου 2026",
        "https://www.taxheaven.gr/attachment/33337",
    ),
    "FAQs_E3_13032026_0.pdf": (
        "aade-faq-e3-2026.txt",
        "ΑΑΔΕ: Συχνές ερωτήσεις και απαντήσεις για τη συμπλήρωση του Ε3, 13 Μαρτίου 2026",
        "https://www.aade.gr/sites/default/files/2026-03/FAQs_E3_13032026_0.pdf",
    ),
    "dt_16.3.2026._0.pdf": (
        "aade-deltio-dilwseis-2026.txt",
        "ΑΑΔΕ: Δελτίο Τύπου για την υποβολή των δηλώσεων φορολογίας εισοδήματος 2025, 16 Μαρτίου 2026",
        "https://www.aade.gr/sites/default/files/2026-03/dt_16.3.2026._0.pdf",
    ),
    "FAQs_myDATAapp_el.pdf": (
        "aade-faq-mydataapp.txt",
        "ΑΑΔΕ: Συχνές ερωτήσεις και απαντήσεις για την εφαρμογή myDATAapp, 21 Φεβρουαρίου 2025",
        "https://www.aade.gr/sites/default/files/myDATAapp/FAQs_myDATAapp_el.pdf",
    ),
}

# A line that starts one of these begins a new paragraph
NEW_BLOCK = re.compile(r"^(Άρθρο|Αρθρο|ΑΡΘΡΟ|ΚΕΦΑΛΑΙΟ|ΜΕΡΟΣ|ΤΜΗΜΑ|ΤΙΤΛΟΣ|\d+\.\s*Ε\b|Α\s|\d+\.|[α-ω]{1,3}\)|[•\-–]\s)")
DISCLAIMER = "Το κείμενο αυτό αποτελεί απλώς εργαλείο τεκμηρίωσης"


def unreadable(line: str) -> bool:
    """Text from a PDF font without a character map: Latin letters and symbols where Greek should be."""
    letters = [c for c in line if c.isalpha()]
    if len(line) < 20 or not letters:
        return False
    greek = sum(1 for c in letters if "Ͱ" <= c <= "Ͽ" or "ἀ" <= c <= "῿")
    return greek / len(letters) < 0.3 and bool(re.search(r"[;=<>@\\^_`\[\]]", line))


def clean(raw: str) -> str:
    lines = [line.strip() for line in raw.split("\n")]
    out: list[str] = []
    for line in lines:
        if unreadable(line):  # e.g. tables printed with such fonts: see the hand-made notes for those
            continue
        if not line or re.fullmatch(r"\d{1,4}", line):  # empty lines and page numbers
            continue
        if re.search(r"\.{5,}\s*\d{1,4}$", line) or re.fullmatch(r"[.\s\d]+", line):  # table of contents
            continue
        if line.startswith(DISCLAIMER) or line.startswith("των σχετικών νόμων είναι εκείνα"):
            continue
        if line.startswith("παραδρομής παράλειψη"):
            continue
        if out and not NEW_BLOCK.match(line) and not re.search(r"[.:;·»]$", out[-1]):
            # The previous line was cut mid-sentence: glue (and undo hyphenation)
            out[-1] = out[-1][:-1] + line if out[-1].endswith("-") else f"{out[-1]} {line}"
        else:
            out.append(line)
    text = "\n\n".join(out)
    return re.sub(r"[ \t]{2,}", " ", text)


def main(folder: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for pdf_name, (out_name, title, url) in SOURCES.items():
        pdf = folder / pdf_name
        if not pdf.exists():
            print(f"skip {pdf_name}: not downloaded")
            continue
        raw = "\n".join(page.extract_text() or "" for page in PdfReader(pdf).pages)
        text = clean(raw)
        header = (
            f"# {title}\n\nΠηγή: {url}\nΤο κείμενο εξήχθη αυτόματα από το PDF. Αυθεντικά είναι τα κείμενα του ΦΕΚ.\n\n"
        )
        (OUT / out_name).write_text(header + text + "\n", encoding="utf-8")
        print(f"{out_name}: {len(text):,} characters")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
