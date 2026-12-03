"""python run.py                      start watcher + UI + WebSocket
python run.py backfill INFY --days 400 --all
python run.py add file.pdf --symbol INFY --url https://...   (manual fallback)
python run.py export                write samples/ for the repo
python run.py subscribe             example downstream consumer
"""
import argparse
import asyncio
import hashlib
import json
import logging
import shutil
from datetime import datetime
from pathlib import Path

from concall import config, db, ingest, pipeline


def export():
    for event in db.summaries_after(0):
        s = event["summary"]
        folder = config.ROOT / "samples" / f"{s['nse_symbol']}_{event['seq']}"
        folder.mkdir(parents=True, exist_ok=True)
        with db.connect() as con:
            path = con.execute("SELECT f.text_path FROM filings f JOIN summaries s ON s.filing_id=f.id "
                               "WHERE s.seq=?", (event["seq"],)).fetchone()[0]
        shutil.copy(path, folder / "transcript.txt")
        (folder / "summary.json").write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
        (folder / "summary.md").write_text(event["markdown"], encoding="utf-8")
        print("wrote", folder)


async def subscribe():
    import websockets
    async with websockets.connect(f"ws://127.0.0.1:{config.PORT}/ws", max_size=None) as ws:
        async for message in ws:
            event = json.loads(message)
            if event["type"] == "summary":
                print(event["summary"]["company"], event["summary"]["tldr"])
            else:
                print("subscribed")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("backfill")
    p.add_argument("symbol", nargs="?")
    p.add_argument("--days", type=int, default=config.BACKFILL_DAYS)
    p.add_argument("--all", action="store_true")
    p = sub.add_parser("add")
    p.add_argument("pdf", type=Path)
    p.add_argument("--symbol", required=True)
    p.add_argument("--url", required=True)
    p.add_argument("--source", choices=["NSE", "BSE"], default="BSE")
    sub.add_parser("export")
    sub.add_parser("subscribe")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    logging.getLogger("pdfminer").setLevel(logging.ERROR)

    companies = config.companies()
    if getattr(args, "symbol", None):
        companies = [c for c in companies if c["symbol"] == args.symbol.upper()]
        if not companies:
            parser.error("symbol is not listed in companies.json")

    if args.command == "backfill":
        pipeline.backfill(companies, args.days, latest_only=not args.all)
    elif args.command == "add":
        item = ingest.filing(args.source, companies[0], args.url, "transcript",
                             datetime.now().isoformat(), "added manually")
        db.add_filing(item)
        print(pipeline.process(item, pdf_path=args.pdf))
    elif args.command == "export":
        export()
    elif args.command == "subscribe":
        asyncio.run(subscribe())
    else:
        import uvicorn
        from concall.serve import create_app
        uvicorn.run(create_app(), host="127.0.0.1", port=config.PORT)


if __name__ == "__main__":
    main()
