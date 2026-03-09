"""Utilities for downloading and parsing budget PDF annexes."""

from __future__ import annotations

import io
import re
from typing import Dict

import requests
import PyPDF2


def fetch_pdf(url: str) -> bytes:
    """Download a PDF from the given URL and return its bytes.

    Raises ``requests.HTTPError`` on failure.
    """
    resp = requests.get(url)
    resp.raise_for_status()
    return resp.content


def extract_annexes(pdf_bytes: bytes) -> Dict[str, str]:
    """Extract text grouped by annex heading from a PDF.

    The routine looks for lines containing "Annex" or "Annexure" followed
    by a number (English or Nepali), or Nepali "अनुसूची" followed by a
    Nepali numeral.  All subsequent lines are associated with that annex
    until a new heading is found.

    Returns a dictionary mapping annex title to concatenated text.
    """
    reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
    annexes: Dict[str, str] = {}
    # Match: English "Annex(ure) 1" OR Nepali "अनुसूची १" (and variants)
    pattern = re.compile(
        r"(?i)(Annex(?:ure)?\s*\d+|अनुसूची\s*[०-९]+)"
    )
    current: str | None = None

    for page in reader.pages:
        text = page.extract_text() or ""
        for line in text.splitlines():
            m = pattern.search(line)
            if m:
                current = m.group(1).strip()
                annexes.setdefault(current, "")
                annexes[current] += line + "\n"
            elif current:
                annexes[current] += line + "\n"
    if not annexes:
        # return full document text so caller can still see something
        full = []
        reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
        for page in reader.pages:
            full.append(page.extract_text() or "")
        return {"Full document": "\n".join(full)}
    return annexes
