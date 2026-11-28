import pytest
from src.ingest import IngestError, from_file, from_pdf_bytes, from_text, from_url, html_to_text

LONG = "The incident began at 11:20 UTC. " * 30


def test_from_text_ok():
    assert from_text(LONG).origin == "text"


def test_from_text_too_short():
    with pytest.raises(IngestError):
        from_text("too short")


def test_html_strips_scripts():
    out = html_to_text("<html><script>evil()</script><p>Hello report</p></html>")
    assert "Hello report" in out and "evil" not in out


def test_bad_url_scheme():
    with pytest.raises(IngestError):
        from_url("ftp://example.com/x")


def test_missing_file():
    with pytest.raises(IngestError):
        from_file("does-not-exist.md")


def test_file_roundtrip(tmp_path):
    p = tmp_path / "r.md"
    p.write_text(LONG, encoding="utf-8")
    assert from_file(p).name == "r.md"


def test_bad_pdf():
    with pytest.raises(IngestError):
        from_pdf_bytes(b"not a pdf")
