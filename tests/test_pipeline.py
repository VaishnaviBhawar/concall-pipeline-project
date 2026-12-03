"""Offline tests: synthetic PDF, stubbed LLM, no network."""
import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from concall import config, db, extract, ingest, llm, pipeline, summarize
from concall.serve import create_app

COMPANY = {"symbol": "DEMO", "scrip_code": "000000", "name": "Fictional Demo Ltd"}


@pytest.fixture(autouse=True)
def temp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path / "data")


def make_pdf(path, pages=8):
    c = canvas.Canvas(str(path), pagesize=A4)
    for page in range(1, pages + 1):
        c.setFont("Helvetica", 10)
        c.drawString(50, 810, "Fictional Demo Ltd Q2 FY27 Earnings Conference Call")
        y = 780
        if page == 1:
            c.drawString(50, y, "Transcript of earnings conference call held on October 20, 2026")
            y -= 20
        for i in range(24):
            speaker = "Moderator: " if i % 8 == 0 else ""
            c.drawString(50, y, f"{speaker}This is filler sentence {page} {i} about the business and its outlook today.")
            y -= 14
        if page == 2:  # said once, like a real remark (not a running footer)
            c.drawString(50, y, "Management: Revenue for the quarter was Rs 1,250 crore, up 12% year on year.")
        c.drawString(280, 30, f"Page {page} of {pages}")
        c.showPage()
    c.save()
    return path


QUOTE = "Revenue for the quarter was Rs 1,250 crore, up 12% year on year."


def fake_llm(system, user):
    if system == summarize.MAP_PROMPT:
        return {
            "key_metrics": [
                {"metric": "Revenue", "value": "Rs 1,250 crore", "context": "up 12%", "quote": QUOTE},
                {"metric": "Profit", "value": "Rs 999 crore", "context": "", "quote": QUOTE},
            ],
            "guidance": [{"text": "Margins will double", "quote": "we expect margins to double next year for sure"}],
        }
    return {"selected": {"key_metrics": ["key_metrics-0"]},
            "tldr": [{"line": "Revenue was Rs 1,250 crore.", "ids": ["key_metrics-0"]},
                     {"line": "Profit was Rs 777 crore.", "ids": ["key_metrics-0"]}],
            "tone_score": 1}


def item(source="BSE", url="https://example.invalid/a.pdf"):
    return ingest.filing(source, COMPANY, url, "transcript", "2026-10-22T10:00:00", "transcript")


def test_classification():
    assert ingest.classify("Transcript of the Earnings Conference Call") == "transcript"
    assert ingest.classify("Audio recording of earnings call. Transcript will be uploaded later") == "audio_only"
    assert ingest.classify("Schedule of analyst meet") is None
    assert ingest.classify("Transcript of the Annual General Meeting for investors") is None
    assert ingest.classify("Board meeting outcome: dividend") is None


def test_exchange_row_parsing():
    nse = {"attchmntFile": "https://x/a.pdf", "attchmntText": "Transcript of analyst call",
           "an_dt": "22-Oct-2026 10:00:00"}
    bse = {"ATTACHMENTNAME": "b.pdf", "NEWSSUB": "Earnings call transcript", "NEWS_DT": "2026-10-22T10:00:00.5"}
    assert list(ingest.parse_nse([nse], COMPANY))[0]["filed_at"] == "2026-10-22T10:00:00"
    assert list(ingest.parse_bse([bse], COMPANY))[0]["url"].endswith("AttachLive/b.pdf")


def test_extraction_removes_headers_and_page_numbers(tmp_path):
    text = extract.extract_text(make_pdf(tmp_path / "t.pdf"))
    assert "Page 3 of 8" not in text
    assert text.count("Q2 FY27 Earnings Conference Call") == 0
    assert extract.looks_like_transcript(text)
    assert extract.metadata("Q2 FY27 earnings call held on October 20, 2026") == {
        "quarter": "Q2 FY27", "call_date": "2026-10-20"}


def test_chunks_respect_size_and_keep_everything():
    text = "\n\n".join(f"Speaker: turn {i} " + "word " * 300 for i in range(40))
    chunks = summarize.chunk(text, size=6000)
    assert max(map(len, chunks)) <= 8200
    assert all(any(f"turn {i} " in c for c in chunks) for i in range(40))


def test_end_to_end_grounding_dedup_and_websocket(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "complete_json", fake_llm)
    pdf = make_pdf(tmp_path / "t.pdf")
    with TestClient(create_app(watch=False)) as client, client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "hello"
        first = item()
        db.add_filing(first)
        assert pipeline.process(first, pdf_path=pdf) == "done"
        summary = ws.receive_json()["summary"]
        assert [m["metric"] for m in summary["key_metrics"]] == ["Revenue"]  # invented number dropped
        assert summary["guidance"] == []  # invented quote dropped
        assert summary["tldr"] == ["Revenue was Rs 1,250 crore."]
        assert client.get("/").status_code == 200
        assert len(client.get("/api/summaries").json()) == 1

    second = item("NSE", "https://example.invalid/b.pdf")
    db.add_filing(second)
    assert pipeline.process(second, pdf_path=pdf) == "duplicate"


def test_failures_are_retried_then_dropped(monkeypatch):
    def boom(_):
        raise RuntimeError("exchange blocked us")

    monkeypatch.setattr(ingest, "download", boom)
    db.add_filing(item())
    for _ in range(config.MAX_ATTEMPTS):
        pipeline.process_pending()
    assert db.pending() == []
    assert db.status_counts() == {"failed": 1}


def test_grounding_rejects_changed_numbers():
    source = summarize.normalize("Our order book stands at Rs 4,75,000 crore as of September this year.")
    quote = "order book stands at Rs 4,75,000 crore"
    assert summarize.verify({"text": "Order book is Rs 475000 crore", "quote": quote}, "guidance", source)
    assert not summarize.verify({"text": "Order book is Rs 4,57,000 crore", "quote": quote}, "guidance", source)
