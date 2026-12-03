"""Glue between the stages, plus the unattended watch loop."""
import hashlib
import json
import logging
import threading

from . import config, db, extract, ingest, summarize

log = logging.getLogger("pipeline")


def shingles(text: str) -> set:
    """All 8-word sequences of a document."""
    words = summarize.normalize(text).split()
    return {" ".join(words[i:i + 8]) for i in range(max(1, len(words) - 7))}


def find_duplicate(symbol: str, digest: str, text: str):
    """Same call filed twice (NSE and BSE): identical bytes, or mostly identical text."""
    sample = shingles(text)
    for other in db.processed_documents(symbol):
        if other["sha256"] == digest:
            return other["id"]
        with open(other["text_path"], encoding="utf-8") as handle:
            existing = shingles(handle.read())
        if len(sample & existing) / len(sample) > 0.8:
            return other["id"]
    return None


def process(item: dict, pdf_path=None) -> str:
    if item["kind"] == "audio_only":
        db.update(item["id"], status="audio_only", note="recording filed, waiting for transcript")
        return "audio_only"
    pdf_path = pdf_path or ingest.download(item)
    digest = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    text = extract.extract_text(pdf_path)
    if not extract.looks_like_transcript(text):
        db.update(item["id"], status="skipped", note="document is not a transcript (or only links to one)")
        return "skipped"
    duplicate = find_duplicate(item["symbol"], digest, text)
    if duplicate:
        db.update(item["id"], status="duplicate", note=f"same transcript as {duplicate}")
        return "duplicate"

    folder = config.DATA / "text"
    folder.mkdir(parents=True, exist_ok=True)
    text_path = folder / (item["id"].replace(":", "_") + ".txt")
    text_path.write_text(text, encoding="utf-8")

    result = summarize.summarize(text)
    data = {
        "company": item["company"], "scrip_code": item["scrip_code"], "nse_symbol": item["symbol"],
        **extract.metadata(text),
        "source": item["source"], "source_url": item["url"], "filed_at": item["filed_at"],
        **result,
    }
    db.save_summary(item["id"], item["symbol"], data, summarize.to_markdown(data))
    db.update(item["id"], status="done", sha256=digest, text_path=str(text_path), note=None)
    return "done"


def process_pending():
    for row in db.pending():
        item = json.loads(row["payload"])
        try:
            log.info("%s %s: %s", item["symbol"], item["source"], process(item))
        except Exception as exc:
            log.exception("failed: %s", item["url"])
            db.update(item["id"], status="failed", note=str(exc)[:500], attempts=row["attempts"] + 1)


def poll(companies, days: int):
    for item in ingest.discover(companies, days):
        db.add_filing(item)
    process_pending()


def backfill(companies, days: int, latest_only: bool = True):
    """Queue each company's transcripts; by default only the most recent filing date."""
    for company in companies:
        found = list(ingest.discover([company], days))
        transcripts = [f for f in found if f["kind"] == "transcript"]
        if latest_only and transcripts:
            newest = max(f["filed_at"][:10] for f in transcripts)
            transcripts = [f for f in transcripts if f["filed_at"][:10] == newest]
        log.info("%s: %d transcript filing(s)", company["symbol"], len(transcripts))
        for item in transcripts:
            db.add_filing(item)
    process_pending()


def watch(stop: threading.Event):
    companies = config.companies()
    try:
        if config.BACKFILL_ON_START:
            backfill(companies, config.BACKFILL_DAYS)
    except Exception:
        log.exception("initial backfill failed")
    while not stop.is_set():
        try:
            poll(companies, config.LOOKBACK_DAYS)
        except Exception:  # the service must survive anything a poll throws
            log.exception("poll failed")
        stop.wait(config.POLL_SECONDS)
