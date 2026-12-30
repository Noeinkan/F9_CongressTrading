"""Research archive of the House's old trade filings, for docs/disclosure-model-plan.md.

Downloads the electronic PTR filings of 2014-2020 and reads them with src/parse_ptr_history.py. It never
opens the dashboard's database, and refuses to write inside the repository: `ingest-house` reads
every PDF under data/raw/ and would load them into the site.

    python scripts/house_history_archive.py /opt/congress-history [--years 2014 2020] [--limit 5]

Safe to stop and start again: what is already downloaded or read is kept. It leaves
  index/<year>FD.txt     the Clerk's yearly list
  pdf/<year>/<id>.pdf    the filings
  text/<year>/<id>.json  the text of each page, so the reader can be corrected without opening the PDFs again
  filings.csv            one row per trade filing, paper ones included (listed, not downloaded)
  trades.csv             one row per printed trade, as printed: tickers and amounts not yet checked
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import signal
import sys
import threading
import time
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import requests  # noqa: E402

from src.config import HOUSE_FD_BULK_ZIP_URL, HOUSE_PTR_PDF_URL, USER_AGENT  # noqa: E402
from src.parse_fd import parse_fd_txt  # noqa: E402
from src.parse_ptr_history import count_printed, trades_in_pages  # noqa: E402

DOWNLOADERS, READERS = 3, 3
PAUSE_SECONDS = 0.2  # per downloader, the site's own default between two filings
READ_SECONDS = 180
#: This many failures in a row means the Clerk is refusing us: stop instead of insisting.
GIVE_UP_AFTER = 15
TRADE_FIELDS = ("transaction_date", "notification_date", "transaction_type", "asset", "printed_ticker", "amount_range",
                "owner_code", "filing_status", "details", "source_page")
FILING_FIELDS = ("year", "doc_id", "member", "state_district", "filing_date", "kind", "status", "pages", "trades", "printed", "sha256")

_failures = 0
_lock = threading.Lock()


def is_electronic(doc_id: str) -> bool:
    """Filings made online have 8-digit ids starting with 2; the others are scanned paper."""
    return len(doc_id) == 8 and doc_id.isdigit() and doc_id.startswith("2")


def fetch(url: str) -> bytes:
    """The body, after up to three tries; raises with the reason otherwise."""
    problem = ""
    for wait in (0, 3, 10):
        time.sleep(wait)
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
        except requests.RequestException as exc:
            problem = type(exc).__name__
            continue
        if r.status_code == 200:
            return r.content
        problem = f"HTTP {r.status_code}"
        if r.status_code == 404:
            break
    raise RuntimeError(problem)


def save(path: Path, body: bytes) -> None:
    """Whole or not at all, so a stopped run never leaves half a file that looks complete."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(body)
    part.replace(path)


def index(root: Path, year: int) -> list[dict]:
    """The year's trade filings, each id once."""
    txt = root / "index" / f"{year}FD.txt"
    if not txt.exists():
        with zipfile.ZipFile(io.BytesIO(fetch(HOUSE_FD_BULK_ZIP_URL.format(year=year)))) as z:
            save(txt, z.read(next(n for n in z.namelist() if n.lower().endswith(".txt"))))
    out: dict[str, dict] = {}
    for row in parse_fd_txt(txt, "House"):
        doc_id = row["doc_id"] or ""
        if (row["filing_type"] or "").upper() == "P" and doc_id:
            out.setdefault(doc_id, {"year": year, **{k: row[k] for k in ("doc_id", "member", "state_district", "filing_date")},
                                    "kind": "electronic" if is_electronic(doc_id) else "paper"})
    return list(out.values())


def download(root: Path, filing: dict) -> str:
    """"" when the PDF is on disk, else why it is not."""
    global _failures
    pdf = root / "pdf" / str(filing["year"]) / f"{filing['doc_id']}.pdf"
    if pdf.exists():
        return ""
    with _lock:
        if _failures >= GIVE_UP_AFTER:
            return "not tried: too many failures in a row"
    try:
        body = fetch(HOUSE_PTR_PDF_URL.format(year=filing["year"], doc_id=filing["doc_id"]))
        if not body.startswith(b"%PDF"):
            raise RuntimeError("not a PDF")
        save(pdf, body)
        problem = ""
    except RuntimeError as exc:
        problem = str(exc)
    with _lock:
        _failures = _failures + 1 if problem else 0
    time.sleep(PAUSE_SECONDS)
    return problem


def extract(pdf: Path, target: Path) -> str:
    """Save the text of one PDF; "" or the reason it failed. Runs in a process of its own."""
    if target.exists():
        return ""
    import pdfplumber

    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("too slow")))
        signal.alarm(READ_SECONDS)
    try:
        with pdfplumber.open(pdf) as doc:
            texts = [page.extract_text() or "" for page in doc.pages]
    except Exception as exc:  # noqa: BLE001 - one bad PDF must not end the run
        return f"{type(exc).__name__}: {exc}"[:120]
    finally:
        if hasattr(signal, "SIGALRM"):
            signal.alarm(0)
    save(target, json.dumps({"sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(), "pages": texts}).encode())
    return ""


def write_csv(path: Path, fields: tuple[str, ...], rows: list[dict]) -> None:
    text = io.StringIO()
    writer = csv.DictWriter(text, fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    save(path, text.getvalue().encode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", type=Path)
    parser.add_argument("--years", nargs=2, type=int, default=(2014, 2020), metavar=("FIRST", "LAST"))
    parser.add_argument("--limit", type=int, help="only this many electronic filings a year, for a trial")
    args = parser.parse_args()
    root = args.root.resolve()
    if root == REPO or REPO in root.parents:
        parser.error("the archive must stay outside the repository, or the site would load it")

    began = time.time()
    filings = [f for year in range(args.years[0], args.years[1] + 1) for f in index(root, year)]
    todo = [f for f in filings if f["kind"] == "electronic"]
    if args.limit:
        seen: Counter = Counter()
        todo = [f for f in todo if seen.update([f["year"]]) or seen[f["year"]] <= args.limit]
    print(f"{len(filings)} trade filings listed, {len(todo)} electronic to fetch and read", flush=True)

    with ThreadPoolExecutor(DOWNLOADERS) as web, ProcessPoolExecutor(READERS) as readers:
        def one(filing: dict) -> str:
            problem = download(root, filing)
            if problem:
                return f"not downloaded: {problem}"
            name = Path(str(filing["year"])) / filing["doc_id"]
            waiting[filing["doc_id"], filing["year"]] = readers.submit(
                extract, root / "pdf" / name.with_suffix(".pdf"), root / "text" / name.with_suffix(".json"))
            return ""

        waiting: dict = {}
        for n, (filing, problem) in enumerate(zip(todo, web.map(one, todo), strict=True), 1):
            filing["status"] = problem
            if n % 250 == 0:
                print(f"{n} of {len(todo)} fetched, {time.time() - began:.0f} s", flush=True)
        for filing in todo:
            job = waiting.get((filing["doc_id"], filing["year"]))
            if job is not None and (problem := job.result()):
                filing["status"] = f"not read: {problem}"

    trades = []
    for filing in filings:
        if filing["kind"] == "paper":
            filing["status"] = "paper: not downloaded"
        if filing.get("status") != "":
            continue
        got = json.loads((root / "text" / str(filing["year"]) / f"{filing['doc_id']}.json").read_text())
        rows = trades_in_pages(got["pages"])
        filing |= {"pages": len(got["pages"]), "trades": len(rows), "printed": count_printed("\n".join(got["pages"])),
                   "sha256": got["sha256"], "status": "ok" if rows else "read, no trades found"}
        head = {k: filing[k] for k in ("year", "doc_id", "member", "state_district", "filing_date")}
        trades += [head | {k: row.get(k) for k in TRADE_FIELDS} for row in rows]
    write_csv(root / "filings.csv", FILING_FIELDS, [f for f in filings if "status" in f])
    write_csv(root / "trades.csv", ("year", "doc_id", "member", "state_district", "filing_date", *TRADE_FIELDS), trades)

    for status, count in Counter(f.get("status", "left out by --limit") for f in filings).most_common():
        print(f"{count:6d}  {status}")
    differ = [f for f in filings if "trades" in f and f["trades"] != f["printed"]]
    print(f"{len(trades)} trades; {len(differ)} filings where the count of printed lines differs; {time.time() - began:.0f} s")
    return 1 if any(str(f.get("status", "")).startswith("not ") for f in filings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
