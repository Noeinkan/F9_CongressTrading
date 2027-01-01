from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

if __name__ == "__main__" and (__package__ is None or __package__ == ""):
    import sys
    from pathlib import Path as _Path

    sys.path.append(str(_Path(__file__).resolve().parents[1]))
    __package__ = "src"

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Congress public-disclosure tracker")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest_house_p = sub.add_parser(
        "ingest-house", help="Scarica e ingesta PTR House (2022+)"
    )
    ingest_house_p.add_argument(
        "--force-reparse",
        action="store_true",
        help=(
            "Ri-parsa ogni PDF PTR su disco ignorando la dedup (path, sha256). "
            "Di default ingest-house riprocessa solo i PDF nuovi o modificati."
        ),
    )
    scans_p = sub.add_parser(
        "ingest-house-scans",
        help="Read the House PTRs that are scanned images (text recognition on this machine).",
    )
    scans_p.add_argument(
        "--minutes",
        type=float,
        default=None,
        help="Stop after this many minutes; the rest is read next time. Default: no limit.",
    )
    sub.add_parser(
        "verify-house-coverage",
        help="Verifica metadata FD House su disco e freshness fd_filings (anni da HOUSE_COVERAGE_MIN_YEAR)",
    )
    sub.add_parser("ingest-senate", help="Ingesta PTR Senate (manuale)")
    ingest_oge_p = sub.add_parser(
        "ingest-oge", help="Ingesta filing OGE Executive (278-T + 278e) da data/raw/oge/"
    )
    ingest_oge_p.add_argument(
        "--force-reparse",
        action="store_true",
        help=(
            "Ri-parsa ogni PDF OGE su disco ignorando la dedup (path, sha256). "
            "Di default ingest-oge riprocessa solo i PDF nuovi o non ancora ingeriti."
        ),
    )
    ingest_oge_p.add_argument(
        "--filer",
        type=str,
        default=None,
        metavar="NAME",
        help="Nome filer di override (normalmente preso dal registry OGE).",
    )
    sub.add_parser("ingest-all", help="Esegue ingestione House + Senate + OGE")

    dl_oge = sub.add_parser(
        "download-oge",
        help="Scarica PDF OGE Executive dal registro in src/oge_source.py in data/raw/oge/",
    )
    dl_oge.add_argument(
        "--filer",
        type=str,
        default=None,
        metavar="NAME",
        help="Filtra il registro per filer (es. 'Donald J. Trump'). Default: tutti i filer registrati.",
    )
    dl_oge.add_argument(
        "--overwrite",
        action="store_true",
        help="Riscarica anche se il PDF è già presente su disco.",
    )

    dl_senate = sub.add_parser(
        "download-senate",
        help="Scarica i PTR elettronici del Senato da efdsearch.senate.gov in data/raw/senate/ (esegui in locale)",
    )
    dl_senate.add_argument(
        "--since",
        type=str,
        default=None,
        metavar="YYYY",
        help="Anno di deposito minimo (default: SENATE_EFD_DOWNLOAD_MIN_YEAR / config).",
    )
    dl_senate.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Scarica al massimo N PTR elettronici (utile per test).",
    )
    dl_senate.add_argument(
        "--overwrite",
        action="store_true",
        help="Riscarica anche se l'HTML è già presente su disco.",
    )

    sub.add_parser(
        "poll-senate-fmp",
        help=(
            "Fetch the newest 25 Senate trades from FMP into data/raw/senate/fmp/ "
            "(needs FMP_API_KEY; the server runs it every 30 minutes, ingest-senate parses the files)"
        ),
    )

    dl = sub.add_parser(
        "download-house-fd",
        help="Scarica bulk FD annuali (.zip) dal Clerk della House in data/raw/house/",
    )
    dl.add_argument(
        "--years",
        type=int,
        nargs="*",
        default=None,
        metavar="YEAR",
        help="Anni (default: da START_YEAR config fino all'anno corrente)",
    )
    dl.add_argument("--overwrite", action="store_true", help="Riscarica anche se .txt già presente")
    dl.add_argument(
        "--refresh",
        action="store_true",
        help=(
            "Riscarica sempre l'indice dell'anno corrente (e del precedente a gen-feb), come il "
            "pulsante Refresh: senza, un indice gia su disco non viene mai aggiornato."
        ),
    )
    dl.add_argument(
        "--zip-only",
        action="store_true",
        help="Solo zip; l'estrazione avviene al prossimo ingest-house",
    )

    export = sub.add_parser("export-csv", help="Esporta CSV normalizzato da SQLite")
    export.add_argument("--out", type=Path, default=Path("data/congress_trades.csv"))
    export.add_argument(
        "--polygon-pnl",
        action="store_true",
        help="Aggiunge colonne stima prezzi/return via Polygon (cache SQLite; richiede POLYGON_API_KEY salvo --polygon-pnl-cache-only).",
    )
    export.add_argument(
        "--polygon-pnl-cache-only",
        action="store_true",
        help="Solo lettura da polygon_daily_bar_cache (nessuna chiamata API).",
    )
    export.add_argument(
        "--polygon-pnl-refresh",
        action="store_true",
        help="Riscarica barre giornaliere da Polygon per ogni ticker anche se la cache copre l'intervallo.",
    )
    export.add_argument(
        "--as-of",
        type=str,
        default=None,
        metavar="YYYY-MM-DD",
        help="Data di riferimento per prezzo 'as of' (default: oggi). Usato con --polygon-pnl.",
    )

    warm_poly = sub.add_parser(
        "warm-polygon-price-cache",
        help="Precarica in SQLite le barre giornaliere Polygon per ticker/date dei trade (utile prima della dashboard).",
    )
    warm_poly.add_argument(
        "--as-of",
        type=str,
        default=None,
        metavar="YYYY-MM-DD",
        help="Data inclusa nel range (default: oggi).",
    )
    warm_poly.add_argument(
        "--refresh",
        action="store_true",
        help="Forza riscarico API anche se la cache copre l'intervallo.",
    )
    warm_poly.add_argument(
        "--cache-only",
        action="store_true",
        help="Non chiamare Polygon (no-op utile per test; di solito non serve).",
    )
    warm_poly.add_argument(
        "--progress-every",
        type=int,
        default=25,
        metavar="N",
        help="Stampa una riga di avanzamento ogni N ticker (0 = silenzioso, default 25).",
    )

    warm_yahoo = sub.add_parser(
        "warm-yahoo-price-cache",
        help="Precarica in SQLite le barre giornaliere Yahoo per ticker/date dei trade.",
    )
    warm_yahoo.add_argument("--as-of", type=str, default=None, metavar="YYYY-MM-DD")
    warm_yahoo.add_argument("--refresh", action="store_true")
    warm_yahoo.add_argument("--cache-only", action="store_true")
    warm_yahoo.add_argument("--progress-every", type=int, default=25, metavar="N")

    warm_both = sub.add_parser(
        "warm-price-cache",
        help="Precarica Yahoo + Polygon in parallelo (tabelle cache separate per A/B).",
    )
    warm_both.add_argument("--as-of", type=str, default=None, metavar="YYYY-MM-DD")
    warm_both.add_argument("--refresh", action="store_true")
    warm_both.add_argument("--cache-only", action="store_true")
    warm_both.add_argument("--progress-every", type=int, default=25, metavar="N")

    export_fd = sub.add_parser("export-fd-csv", help="Esporta CSV dai report FD")
    export_fd.add_argument("--out", type=Path, default=Path("data/fd_filings.csv"))

    export_review = sub.add_parser("export-review-csv", help="Esporta CSV delle transazioni da revisionare")
    export_review.add_argument("--out", type=Path, default=Path("data/review_queue.csv"))

    export_behaviour = sub.add_parser(
        "export-behaviour-patterns",
        help="Write unusual trades, busy spells and shared-timing clusters vs each politician's 12-month history",
    )
    export_behaviour.add_argument("--out-dir", type=Path, default=Path("data"))

    sub.add_parser(
        "export-after-disclosure",
        help="Count how many politicians stand out after disclosure, against luck, for the Members page",
    )

    export_recent = sub.add_parser(
        "export-recent-trades",
        help="Write data/db/recent_trades.json, the recently filed trades SearchForAlpha's digest reads",
    )
    export_recent.add_argument("--out", type=Path, default=None)

    brief_p = sub.add_parser(
        "signals-brief",
        help="Print the week's facts: who filed, what is unusual for them, sectors, price moves. Sends and stores nothing",
    )
    brief_p.add_argument("--days", type=int, default=7, help="How many days back (by the day the rows were loaded).")
    brief_p.add_argument("--json", action="store_true", help="The same facts as JSON, for the summary writer.")

    report_p = sub.add_parser(
        "signals-report",
        help="Print the digest's 'In short' section as it would be sent. Sends and stores nothing",
    )
    report_p.add_argument("--days", type=int, default=7, help="How many days back (by the day the rows were loaded).")
    report_p.add_argument("--no-ai", action="store_true", help="The fixed text, without asking Gemini.")
    report_p.add_argument("--facts", action="store_true", help="Also print the numbered facts given to Gemini.")

    rr = sub.add_parser(
        "re-resolve-tickers",
        help="Ricalcola ticker/issuer su tutte le transazioni SQLite (no re-parse PDF; usa testo disclosure + cache/API)",
    )
    rr.add_argument(
        "--clear-asset-cache",
        action="store_true",
        help="Svuota asset_resolution_cache prima del ricalcolo. Di solito non serve: le voci fallite (ticker vuoto, source none/skipped) vengono ri-interrogate automaticamente.",
    )

    emp = sub.add_parser(
        "enrich-member-parties",
        help=(
            "Riempie members.party da data/legislators_parties.json "
            "(unitedstates/congress-legislators). Serve per bipartisan trades e filtri party."
        ),
    )
    emp.add_argument(
        "--refresh",
        action="store_true",
        help="Riscarica legislators-current/historical YAML e riscrive data/legislators_parties.json.",
    )
    emp.add_argument(
        "--overwrite",
        action="store_true",
        help="Sovrascrive anche party già valorizzati (default: solo celle vuote).",
    )

    # --- Notifiche Telegram --------------------------------------------------
    notify_events_p = sub.add_parser(
        "notify-events",
        help=(
            "Invia un messaggio Telegram con le transazioni notevoli ingerite "
            "dall'ultimo run (grandi importi, opzioni, cluster, filing in ritardo). "
            "Silenzioso se non c'e nulla di notevole."
        ),
    )
    notify_events_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Stampa il messaggio su stdout senza inviarlo e senza toccare lo stato.",
    )

    notify_digest_p = sub.add_parser(
        "notify-digest",
        help=(
            "Invia il riepilogo settimanale + stato pipeline. Si auto-limita al "
            "giorno configurato (CONGRESS_NOTIFY_DIGEST_WEEKDAY), quindi puo essere "
            "chiamato ogni notte."
        ),
    )
    notify_digest_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Stampa il messaggio su stdout senza inviarlo.",
    )
    notify_digest_p.add_argument(
        "--force",
        action="store_true",
        help="Invia anche se oggi non e il giorno del digest (o se e gia stato inviato).",
    )

    notify_test_p = sub.add_parser(
        "notify-test",
        help="Invia un singolo messaggio di prova: verifica token bot e chat id.",
    )
    notify_test_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Stampa il messaggio senza inviarlo.",
    )

    notify_failure_p = sub.add_parser(
        "notify-failure",
        help="Segnala su Telegram che il job notturno e fallito (usato dal trap di nightly_ingest.sh).",
    )
    notify_failure_p.add_argument(
        "--message",
        default="",
        help="Dettaglio da includere nell'alert.",
    )
    notify_failure_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Stampa il messaggio senza inviarlo.",
    )

    nightly_status_p = sub.add_parser(
        "nightly-status",
        help="Registra l'esito del job notturno mostrato nella dashboard (usato da nightly_ingest.sh).",
    )
    nightly_status_p.add_argument("event", choices=["start", "problem", "fail", "finish"])
    nightly_status_p.add_argument("--message", default="", help="Testo mostrato nella dashboard.")

    return parser


def _read_new_scans() -> None:
    """Scanned House filings, within the nightly time limit; never fails the night."""
    from .ingest_house_scans import ingest_house_scans, scan_max_minutes

    minutes = scan_max_minutes()
    if minutes <= 0:
        return
    try:
        ingest_house_scans(max_minutes=minutes)
    except Exception as exc:
        print(f"Scanned House filings skipped: {exc}", flush=True)


def main() -> None:
    from datetime import datetime

    from .config import START_YEAR
    from .export_csv import export_csv, export_fd_csv, export_review_csv
    from .ingest_house import ingest_house
    from .ingest_oge import ingest_oge
    from .ingest_senate import ingest_senate
    from .utils import make_console_safe

    make_console_safe()
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "nightly-status":
        from . import nightly_status

        if args.event == "start":
            nightly_status.record_start()
        elif args.event == "problem":
            nightly_status.record_problem(args.message)
        elif args.event == "fail":
            nightly_status.record_failure(args.message)
        else:
            nightly_status.record_finish()
        return

    if args.command == "download-oge":
        from .download_oge import download_oge_filings

        filer = getattr(args, "filer", None)
        overwrite = bool(getattr(args, "overwrite", False))
        downloaded, already_present = download_oge_filings(
            filer_name=filer,
            overwrite=overwrite,
        )
        print(
            f"download-oge: {downloaded} downloaded, {already_present} already present."
        )
        return

    if args.command == "download-senate":
        from .download_senate_efd import download_senate_efd

        min_year = None
        if getattr(args, "since", None):
            raw = str(args.since).strip()[:4]
            if not raw.isdigit():
                raise SystemExit("Argomento --since non valido (usa un anno YYYY).")
            min_year = int(raw)
        downloaded, already_present = download_senate_efd(
            min_year=min_year,
            limit=getattr(args, "limit", None),
            overwrite=bool(getattr(args, "overwrite", False)),
        )
        print(f"download-senate: {downloaded} downloaded, {already_present} already present.")
        return

    if args.command == "poll-senate-fmp":
        from .senate_fmp import FmpError, gap_alert_detail, poll_senate_fmp

        try:
            result = poll_senate_fmp()
        except FmpError as exc:
            # No Telegram here: this runs every 30 minutes. The nightly
            # ingest-senate polls once more and alerts if it fails too.
            raise SystemExit(f"poll-senate-fmp: {exc}")
        print(result.summary())
        if result.possible_gap:
            from .notify.service import send_notice

            send_notice("Senate trades may be missing", gap_alert_detail(result))
        return

    if args.command == "download-house-fd":
        from .download_house_fd import (
            download_house_fd_bulk,
            failed_refresh_years,
            house_fd_refresh_force_years,
        )

        now = datetime.now()
        if args.years is None:
            years = list(range(START_YEAR, now.year + 1))
        else:
            years = list(args.years)
        # Same rule as the dashboard Refresh job (src/api/jobs.py), so the nightly
        # run and the button discover new House filings the same way.
        force_years = house_fd_refresh_force_years(now) if args.refresh else set()
        completed = download_house_fd_bulk(
            years,
            overwrite=args.overwrite,
            extract=not args.zip_only,
            force_years=force_years,
        )
        failed = failed_refresh_years(force_years, completed, now)
        if failed:
            raise SystemExit(f"download-house-fd: index not refreshed for {failed}; the copy on disk was kept.")
        return

    if args.command == "ingest-house":
        # --force-reparse: shortcut for HOUSE_INGEST_FORCE_REPARSE_PDFS=1.
        # Default is to only ingest new/changed PDFs (relies on files_ingested).
        if getattr(args, "force_reparse", False):
            os.environ["HOUSE_INGEST_FORCE_REPARSE_PDFS"] = "1"
        ingest_house()
    elif args.command == "ingest-house-scans":
        from .ingest_house_scans import ingest_house_scans

        ingest_house_scans(max_minutes=args.minutes)
    elif args.command == "verify-house-coverage":
        from .db import get_connection, init_db
        from .house_coverage import print_house_coverage_report

        conn = get_connection()
        init_db(conn)
        print_house_coverage_report(conn)
        conn.close()
    elif args.command == "ingest-senate":
        ingest_senate()
    elif args.command == "ingest-oge":
        filer = getattr(args, "filer", None)
        if getattr(args, "force_reparse", False):
            os.environ["OGE_INGEST_FORCE_REPARSE_PDFS"] = "1"
        ingest_oge(filer_name=filer, force_reparse=bool(getattr(args, "force_reparse", False)))
    elif args.command == "ingest-all":
        # Here rather than inside ingest_house: a test ingesting from pytest's
        # temp dir must not have its own rows deleted by the cleanup.
        from .db import get_connection
        from .pytest_leftovers import delete_pytest_leftovers

        cleanup_conn = get_connection()
        try:
            leftovers = delete_pytest_leftovers(cleanup_conn)
        finally:
            cleanup_conn.close()
        if leftovers["filings"] or leftovers["files_ingested"]:
            print(f"Removed rows left by an old test run: {leftovers}")
        ingest_house()
        _read_new_scans()
        ingest_senate()
        ingest_oge()
    elif args.command == "export-csv":
        from datetime import date as date_cls

        as_of: date_cls | None = None
        if getattr(args, "as_of", None):
            try:
                as_of = date_cls.fromisoformat(str(args.as_of).strip()[:10])
            except ValueError:
                raise SystemExit("Argomento --as-of non valido (usa YYYY-MM-DD).") from None
        export_csv(
            args.out,
            polygon_pnl=bool(getattr(args, "polygon_pnl", False)),
            polygon_pnl_cache_only=bool(getattr(args, "polygon_pnl_cache_only", False)),
            polygon_pnl_refresh=bool(getattr(args, "polygon_pnl_refresh", False)),
            as_of=as_of,
        )
    elif args.command == "export-fd-csv":
        export_fd_csv(args.out)
    elif args.command == "export-review-csv":
        export_review_csv(args.out)
    elif args.command == "export-behaviour-patterns":
        from .patterns_export import export_behaviour_patterns

        print(export_behaviour_patterns(args.out_dir))
    elif args.command == "export-after-disclosure":
        from .after_disclosure_export import export_after_disclosure

        print(export_after_disclosure())
    elif args.command == "export-recent-trades":
        from .recent_trades_export import export_recent_trades

        print(export_recent_trades(args.out))
    elif args.command == "warm-polygon-price-cache":
        from datetime import date as date_cls

        from .db import get_connection, init_db
        from .polygon_prices import warm_polygon_price_cache_for_db

        as_of = date_cls.today()
        if getattr(args, "as_of", None):
            try:
                as_of = date_cls.fromisoformat(str(args.as_of).strip()[:10])
            except ValueError:
                raise SystemExit("Argomento --as-of non valido (usa YYYY-MM-DD).") from None
        cache_only = bool(getattr(args, "cache_only", False))
        if not cache_only and not (os.getenv("POLYGON_API_KEY") or "").strip():
            raise SystemExit("POLYGON_API_KEY mancante (oppure usa --cache-only per non chiamare Polygon).")

        conn = get_connection()
        init_db(conn)
        n = warm_polygon_price_cache_for_db(
            conn,
            as_of=as_of,
            force_refetch=bool(getattr(args, "refresh", False)),
            cache_only=cache_only,
            progress_every=int(getattr(args, "progress_every", 25) or 0),
        )
        conn.close()
        print(f"warm-polygon-price-cache: elaborati {n:,} ticker distinti.")
        # Reach back into the module to surface skip/cache-hit counters if the
        # logger wrote them. We do this by re-querying the cache coverage after
        # the run, so the user can spot-check whether Polygon returned data.
        if not cache_only:
            from .db import get_connection as _gc
            _conn = _gc()
            try:
                cached = _conn.execute(
                    "SELECT COUNT(DISTINCT ticker) AS c FROM polygon_daily_bar_cache"
                ).fetchone()["c"]
                print(
                    f"  → {cached:,} ticker coperti da polygon_daily_bar_cache. "
                    f"({n - cached:,} senza dati — probabilmente ticker non quotati o asset non-equity.)"
                )
            finally:
                _conn.close()
    elif args.command == "warm-yahoo-price-cache":
        from datetime import date as date_cls

        from .db import get_connection, init_db
        from .polygon_prices import warm_yahoo_price_cache_for_db, yahoo_cache_problem

        as_of = date_cls.today()
        if getattr(args, "as_of", None):
            try:
                as_of = date_cls.fromisoformat(str(args.as_of).strip()[:10])
            except ValueError:
                raise SystemExit("Argomento --as-of non valido (usa YYYY-MM-DD).") from None
        conn = get_connection()
        init_db(conn)
        n = warm_yahoo_price_cache_for_db(
            conn,
            as_of=as_of,
            force_refetch=bool(getattr(args, "refresh", False)),
            cache_only=bool(getattr(args, "cache_only", False)),
            progress_every=int(getattr(args, "progress_every", 25) or 0),
        )
        conn.close()
        print(f"warm-yahoo-price-cache: elaborati {n:,} ticker distinti.")
        if not getattr(args, "cache_only", False):
            from .db import get_connection as _gc

            _conn = _gc()
            try:
                cached = _conn.execute(
                    "SELECT COUNT(DISTINCT ticker) AS c FROM yahoo_daily_bar_cache"
                ).fetchone()["c"]
                print(f"  → {cached:,} ticker coperti da yahoo_daily_bar_cache.")
                problem = yahoo_cache_problem(_conn, as_of=as_of)
            finally:
                _conn.close()
            if problem:
                raise SystemExit(f"warm-yahoo-price-cache: {problem}")
    elif args.command == "warm-price-cache":
        from datetime import date as date_cls

        from .db import get_connection, init_db
        from .polygon_prices import warm_price_cache_for_db

        as_of = date_cls.today()
        if getattr(args, "as_of", None):
            try:
                as_of = date_cls.fromisoformat(str(args.as_of).strip()[:10])
            except ValueError:
                raise SystemExit("Argomento --as-of non valido (usa YYYY-MM-DD).") from None
        cache_only = bool(getattr(args, "cache_only", False))
        if not cache_only and not (os.getenv("POLYGON_API_KEY") or "").strip():
            print(
                "Nota: POLYGON_API_KEY mancante — solo Yahoo verrà popolato "
                "(usa --cache-only per saltare entrambe le API).",
                file=sys.stderr,
            )
        conn = get_connection()
        init_db(conn)
        counts = warm_price_cache_for_db(
            conn,
            as_of=as_of,
            force_refetch=bool(getattr(args, "refresh", False)),
            cache_only=cache_only,
            progress_every=int(getattr(args, "progress_every", 100) or 0),
        )
        conn.close()
        yahoo_n = counts.get("yahoo", 0)
        poly_n = counts.get("polygon", 0)
        print(
            f"warm-price-cache: yahoo={yahoo_n:,} ticker, polygon={poly_n:,} ticker."
        )
        if not cache_only:
            from .db import get_connection as _gc

            _conn = _gc()
            try:
                yahoo_cached = _conn.execute(
                    "SELECT COUNT(DISTINCT ticker) AS c FROM yahoo_daily_bar_cache"
                ).fetchone()["c"]
                poly_cached = _conn.execute(
                    "SELECT COUNT(DISTINCT ticker) AS c FROM polygon_daily_bar_cache"
                ).fetchone()["c"]
                print(
                    f"  → yahoo_daily_bar_cache: {yahoo_cached:,} ticker; "
                    f"polygon_daily_bar_cache: {poly_cached:,} ticker."
                )
            finally:
                _conn.close()
    elif args.command == "re-resolve-tickers":
        from .db import get_connection, init_db
        from .re_resolve_tickers import re_resolve_all_transaction_tickers

        conn = get_connection()
        init_db(conn)
        if args.clear_asset_cache:
            conn.execute("DELETE FROM asset_resolution_cache")
            conn.commit()
            print("Cleared asset_resolution_cache (Polygon/OpenFIGI will run per distinct asset).")
        # Fail fast: without an API key every empty-ticker row would just be rewritten to
        # match_source='none', masking the real cause. Opt out with CONGRESS_RE_RESOLVE_NO_KEY_OK=1
        # for sandboxed runs (e.g. CI) that intentionally exercise the no-network path.
        if (
            not (os.getenv("POLYGON_API_KEY") or "").strip()
            and not (os.getenv("OPENFIGI_API_KEY") or "").strip()
            and (os.getenv("CONGRESS_RE_RESOLVE_NO_KEY_OK") or "").strip().lower()
            not in {"1", "true", "yes", "on"}
        ):
            raise SystemExit(
                "re-resolve-tickers needs at least one of POLYGON_API_KEY or OPENFIGI_API_KEY. "
                "Without keys, all empty-ticker rows are written back as match_source='none' "
                "and the cache silently becomes useless. Set CONGRESS_RE_RESOLVE_NO_KEY_OK=1 "
                "to run anyway (no network lookups will happen)."
            )
        processed = re_resolve_all_transaction_tickers(conn)
        print(f"Processed {processed:,} transactions.")
        conn.close()
    elif args.command == "enrich-member-parties":
        from .member_parties import enrich_member_parties

        stats = enrich_member_parties(
            refresh=bool(getattr(args, "refresh", False)),
            overwrite=bool(getattr(args, "overwrite", False)),
        )
        print(
            "enrich-member-parties: "
            f"legislators={stats['legislators']:,} total_members={stats['total']:,} "
            f"matched={stats['matched']:,} updated={stats['updated']:,} "
            f"unmatched={stats['unmatched']:,} skipped={stats['skipped']:,}."
        )
    elif args.command == "signals-brief":
        from .signals.brief import load_brief, render_text

        brief = load_brief(window_days=args.days)
        print(json.dumps(brief, ensure_ascii=False, indent=1) if args.json else render_text(brief))
    elif args.command == "signals-report":
        from .notify.links import DashboardLinks
        from .notify.settings import load_settings
        from .signals.brief import load_brief
        from .signals.summary import build_summary, facts

        brief = load_brief(window_days=args.days)
        if args.facts:
            print("\n".join(f"{k}: {v}" for k, v in facts(brief).items()), end="\n\n")
        summary = build_summary(brief, DashboardLinks(load_settings().dashboard_url), use_ai=not args.no_ai)
        print(summary.html or "Nothing to say.")
        print(f"signals-report: {'written by AI' if summary.by_ai else f'fixed text - {summary.reason}'}")
    elif args.command in {
        "notify-events",
        "notify-digest",
        "notify-test",
        "notify-failure",
    }:
        from .notify.service import (
            run_event_notifications,
            run_weekly_digest,
            send_failure_alert,
            send_test_message,
        )

        dry_run = bool(getattr(args, "dry_run", False))
        if args.command == "notify-events":
            outcome = run_event_notifications(dry_run=dry_run)
        elif args.command == "notify-digest":
            outcome = run_weekly_digest(
                dry_run=dry_run, force=bool(getattr(args, "force", False))
            )
        elif args.command == "notify-test":
            outcome = send_test_message(dry_run=dry_run)
        else:
            outcome = send_failure_alert(
                str(getattr(args, "message", "") or ""), dry_run=dry_run
            )
        print(f"{args.command}: {outcome.status} - {outcome.message}")
        # Non-zero so the nightly log and systemd show a delivery failure. A
        # broken bot token cannot be reported over Telegram itself, so the exit
        # code is the only channel left.
        if not outcome.ok:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
