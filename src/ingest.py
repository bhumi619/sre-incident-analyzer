"""Turn a URL, pasted text, a PDF or a local file into plain source text."""
import io
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Union

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

log = logging.getLogger(__name__)
MIN_CHARS = 500  # shorter than this usually means a failed scrape


class IngestError(Exception):
    """Raised with a human-readable message when input cannot be read."""


@dataclass
class SourceDocument:
    name: str
    origin: str  # "url", "text", "pdf" or "file"
    text: str


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _check_length(text: str, name: str) -> str:
    text = _clean(text)
    if len(text) < MIN_CHARS:
        raise IngestError(
            f"'{name}' gave only {len(text)} characters. The page may need "
            "JavaScript or the file may be a scan. Paste the report text instead."
        )
    return text


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    return soup.get_text("\n")


def from_text(text: str, name: str = "pasted-text") -> SourceDocument:
    return SourceDocument(name, "text", _check_length(text, name))


def from_url(url: str) -> SourceDocument:
    if not url.lower().startswith(("http://", "https://")):
        raise IngestError("URL must start with http:// or https://")
    try:
        resp = requests.get(url, timeout=30, headers={"User-Agent": "incident-analyzer/1.0"})
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise IngestError(f"Could not fetch {url}: {exc}") from exc
    if "pdf" in resp.headers.get("Content-Type", "").lower():
        return from_pdf_bytes(resp.content, url)
    return SourceDocument(url, "url", _check_length(html_to_text(resp.text), url))


def from_pdf_bytes(data: bytes, name: str = "uploaded.pdf") -> SourceDocument:
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "") for p in reader.pages]
    except Exception as exc:  # pypdf raises many error types
        raise IngestError(f"Could not read PDF '{name}': {exc}") from exc
    return SourceDocument(name, "pdf", _check_length("\n\n".join(pages), name))


def from_file(path: Union[str, Path]) -> SourceDocument:
    p = Path(path)
    if not p.exists():
        raise IngestError(f"File not found: {p}")
    if p.suffix.lower() == ".pdf":
        return from_pdf_bytes(p.read_bytes(), p.name)
    doc = from_text(p.read_text(encoding="utf-8", errors="replace"), p.name)
    doc.origin = "file"
    return doc
