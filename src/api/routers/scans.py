"""Rows read from scanned House filings that wait for a person's confirmation."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ...config import HOUSE_PTR_PDF_URL
from ...db import get_connection, init_db
from ...scan_layouts import AMOUNTS
from ...scan_names import ScannedNameMatcher
from ...scan_store import TRADE_TYPES, approve_hold, dismiss_hold, list_holds
from ..repository import invalidate_data_cache
from ..security import require_auth

router = APIRouter(prefix="/api/review/scans", tags=["review"])


class ApproveBody(BaseModel):
    asset_name: str = Field(..., min_length=1, max_length=300)
    transaction_date: str = Field(..., min_length=10, max_length=10)
    transaction_type: str
    amount_range: str
    owner_type: str | None = None


def _pdf_url(row: dict[str, Any]) -> str:
    """The original on the Clerk's site, opened at the page the row came from."""
    year = str(row.get("filing_date") or "")[:4]
    if not year or not row.get("doc_id"):
        return ""
    return f"{HOUSE_PTR_PDF_URL.format(year=year, doc_id=row['doc_id'])}#page={row['source_page']}"


@router.get("")
def scan_holds(
    limit: int = Query(25, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _user: str = Depends(require_auth),
) -> dict[str, Any]:
    conn = get_connection()
    try:
        init_db(conn)
        rows, total = list_holds(conn, limit=limit, offset=offset)
    finally:
        conn.close()
    return {
        "rows": [{**row, "pdf_url": _pdf_url(row)} for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "trade_types": list(TRADE_TYPES),
        "amounts": list(AMOUNTS),
    }


@router.post("/{hold_id}/approve")
def approve(hold_id: int, body: ApproveBody, _user: str = Depends(require_auth)) -> dict[str, Any]:
    """Save the row as a trade, with the values confirmed on screen."""
    conn = get_connection()
    try:
        init_db(conn)
        transaction_id = approve_hold(
            conn,
            ScannedNameMatcher(conn),
            hold_id,
            asset=body.asset_name,
            transaction_date=body.transaction_date,
            transaction_type=body.transaction_type,
            amount_range=body.amount_range,
            owner_type=body.owner_type,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc.args[0])) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        conn.close()
    invalidate_data_cache()
    return {"ok": True, "transaction_id": transaction_id}


@router.post("/{hold_id}/dismiss")
def dismiss(hold_id: int, _user: str = Depends(require_auth)) -> dict[str, Any]:
    conn = get_connection()
    try:
        init_db(conn)
        dismiss_hold(conn, hold_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc.args[0])) from exc
    finally:
        conn.close()
    return {"ok": True}
