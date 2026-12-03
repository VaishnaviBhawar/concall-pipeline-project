# Concall pipeline

Watches NSE and BSE for earnings-call transcripts, extracts the text, produces a grounded
structured summary and streams it over a WebSocket.

    ingest.py -> extract.py -> summarize.py -> serve.py   (state in SQLite, pipeline.py glues)

## Setup and run
Python 3.10+. OCR also needs the Tesseract program (optional).

    python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env                                 # add LLM_API_KEY
    python run.py                                        # watcher + UI + WebSocket

UI: http://127.0.0.1:8000 · Feed: `ws://127.0.0.1:8000/ws?since=0` · Health: `/api/status`

    python run.py subscribe                     # example downstream consumer
    python run.py backfill INFY --days 400 --all
    python run.py add file.pdf --symbol INFY --url <filing url> --source BSE
    python run.py export                        # writes samples/
    python -m pytest                            # offline tests

Companies (7 sectors) are in `companies.json`.

## Design decisions and trade-offs
- **Polling** every 60s, per company, on both exchanges. Neither offers a public push feed
  that I used, so detection latency is about one cycle (longer while a summary is running,
  because processing is sequential).
- **Scraping:** separate sessions, browser headers, cookie warm-up for NSE, 1.5s spacing,
  exponential backoff, BSE history-folder fallback, PDFs cached on disk.
- **Classification:** keywords on announcement metadata, then a content check after extraction.
- **De-duplication:** filing id, then file hash, then 8-word-sequence overlap above 80%
  (catches the same call with different cover letters).
- **Long transcripts:** speaker-aware ~12k-character chunks with one turn of overlap.
- **Faithfulness:** each claim carries a verbatim quote. Code rejects claims whose quote is not
  in the transcript or whose numbers are not in that evidence. The reduce step only selects
  claim ids, so it cannot rewrite facts.
- **Delivery:** the WebSocket reads from SQLite by sequence number, so a consumer that
  reconnects with `?since=` misses nothing.

## Schema changes
Added `quote` on every claim (auditable), `filed_at`, `tone_score` and `verification` counts.
`quarter` and `call_date` come from the document and are `null` if not found.

## Limitations
- Exchange endpoints are unofficial and can change or block clients. Use `run.py add` then.
- Quote checks prove the evidence exists, not that the paraphrase is a fair reading of it.
  TL;DR lines are only checked for cited ids and numbers. Spot-check before relying on them.
- Spelled-out numbers ("twelve percent") are not checked.
- XBRL is not parsed; metadata comes from the announcement APIs and the document.
- Transcripts that are only linked from a cover letter are marked `skipped`.
- Audio-only filings are recorded, not transcribed.
- Column and speaker detection are heuristics; OCR quality depends on the scan.
- A revised transcript that is over 80% the same is treated as a duplicate.
- No authentication on the feed; it binds to localhost.

## With more time
XBRL parsing, following transcript links, parallel workers, a labelled evaluation set for
classification and summary accuracy, an entailment check on paraphrases, Docker.
# concall-pipeline-project
# concall-pipeline-project
