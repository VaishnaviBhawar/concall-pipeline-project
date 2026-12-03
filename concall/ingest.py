"""Stage 1: find concall transcript filings on NSE and BSE and download them."""
import hashlib
import logging
import re
import threading
import time
from datetime import date, datetime, timedelta

import requests

from . import config

log = logging.getLogger("ingest")

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/140.0 Safari/537.36")
NSE_HOME = "https://www.nseindia.com"
NSE_API = NSE_HOME + "/api/corporate-announcements"
BSE_HOME = "https://www.bseindia.com"
BSE_API = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
BSE_FILES = BSE_HOME + "/xml-data/corpfiling/"
MIN_GAP = 1.5  # seconds between requests to the same exchange


class Client:
    """One session per exchange, with throttling, retries and cookie refresh."""

    def __init__(self, home: str, warmup: bool = False):
        self.home, self.warmup = home, warmup
        self.lock = threading.Lock()
        self.last = 0.0
        self._reset()

    def _reset(self):
        self.session = requests.Session()

        # BSE returned HTTP 200 with these minimal browser headers in a direct
        # request. Keep the same headers after retries/session resets as well.
        if self.home == BSE_HOME:
            self.session.headers.update({
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://www.bseindia.com/",
                "Origin": "https://www.bseindia.com",
            })
        else:
            self.session.headers.update({
                "User-Agent": USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": self.home + "/",
                "Origin": self.home,
            })
        self.warm = False

    def get(self, url, params=None, tries=4):
        with self.lock:
            error = None
            for attempt in range(tries):
                time.sleep(max(0.0, MIN_GAP - (time.time() - self.last)))
                try:
                    if self.warmup and not self.warm:
                        # NSE sets the cookies its API requires on a normal page visit
                        self.session.get(self.home, timeout=20)
                        self.warm = True
                    self.last = time.time()
                    response = self.session.get(url, params=params, timeout=40)
                    if response.status_code == 404:
                        raise FileNotFoundError(url)
                    response.raise_for_status()
                    return response
                except requests.RequestException as exc:
                    error = exc
                    log.warning("GET %s failed (attempt %d): %s", url, attempt + 1, exc)
                    self._reset()
                    if attempt < tries - 1:
                        time.sleep(2 ** (attempt + 1))
            raise RuntimeError(f"giving up on {url}: {error}")


nse = Client(NSE_HOME, warmup=True)
bse = Client(BSE_HOME)


def classify(text: str) -> str | None:
    """'transcript', 'audio_only' or None, from announcement metadata alone."""
    t = text.lower()
    earnings = re.search(r"earnings|con(ference)?[\s-]*call|concall|analyst|investor", t)
    audio = re.search(r"audio|video|recording", t)
    if "transcript" in t and earnings:
        # "recording uploaded, transcript will follow" is not a transcript yet
        if re.search(r"transcripts?\s+(of\s+\w+\s+)?(will|shall)\b", t):
            return "audio_only" if audio else None
        if re.search(r"\b(agm|annual general meeting|postal ballot)\b", t):
            return None
        return "transcript"
    if audio and earnings:
        return "audio_only"
    return None


def parse_time(value: str) -> str:
    value = (value or "").split(".")[0]
    for fmt in ("%d-%b-%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).isoformat()
        except ValueError:
            pass
    return value


def filing(source, company, url, kind, filed_at, title):
    return {
        "id": f"{source}:{hashlib.sha1(url.encode()).hexdigest()[:16]}",
        "source": source, "url": url, "kind": kind, "filed_at": parse_time(filed_at),
        "title": title.strip(), "symbol": company["symbol"],
        "scrip_code": company["scrip_code"], "company": company["name"],
    }


def parse_nse(rows, company):
    for row in rows:
        url = row.get("attchmntFile") or ""
        title = f"{row.get('desc', '')} {row.get('attchmntText', '')}"
        kind = classify(f"{title} {url.rsplit('/', 1)[-1]}")
        if url.startswith("http") and kind:
            yield filing("NSE", company, url, kind, row.get("an_dt"), title)


def parse_bse(rows, company):
    for row in rows:
        name = row.get("ATTACHMENTNAME") or ""
        title = " ".join(str(row.get(k) or "") for k in ("NEWSSUB", "HEADLINE", "SUBCATNAME", "MORE"))
        kind = classify(title)
        if name and kind:
            yield filing("BSE", company, BSE_FILES + "AttachLive/" + name, kind, row.get("NEWS_DT"), title)


def fetch_nse(company, since: date, until: date):
    rows = nse.get(NSE_API, {
        "index": "equities", "symbol": company["symbol"],
        "from_date": since.strftime("%d-%m-%Y"), "to_date": until.strftime("%d-%m-%Y"),
    }).json()
    return list(parse_nse(rows, company))


def fetch_bse(company, since: date, until: date):
    found = []
    for page in range(1, 11):
        data = bse.get(BSE_API, {
            "pageno": page, "strCat": "-1", "subcategory": "-1",
            "strPrevDate": since.strftime("%Y%m%d"), "strToDate": until.strftime("%Y%m%d"),
            "strSearch": "P", "strScrip": company["scrip_code"], "strType": "C",
        }).json()
        rows = data.get("Table") or []
        found += parse_bse(rows, company)
        total = (data.get("Table1") or [{}])[0].get("ROWCNT", 0)
        if not rows or page * len(rows) >= total:
            break
    return found


def discover(companies, days: int):
    """Query both exchanges; a failure on one never blocks the other."""
    until = date.today()
    since = until - timedelta(days=days)
    for company in companies:
        for fetch in (fetch_nse, fetch_bse):
            try:
                yield from fetch(company, since, until)
            except Exception as exc:  # blocked, HTML instead of JSON, schema change
                log.warning("%s %s: %s", fetch.__name__, company["symbol"], exc)


def download(item: dict):
    """Download (and cache) the attachment. Returns the local path."""
    folder = config.DATA / "raw"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (item["id"].replace(":", "_") + ".pdf")
    if path.exists():
        return path
    client = bse if item["source"] == "BSE" else nse
    try:
        content = client.get(item["url"]).content
    except FileNotFoundError:
        if "/AttachLive/" not in item["url"]:
            raise
        # BSE moves older files to the history folder
        content = client.get(item["url"].replace("/AttachLive/", "/AttachHis/")).content
    if not content.startswith(b"%PDF"):
        raise ValueError("downloaded file is not a PDF")
    temp = path.with_suffix(".part")
    temp.write_bytes(content)
    temp.replace(path)
    return path
