"""Admin endpoints (ingest refresh jobs, deploy, on-demand digest)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..jobs import job_manager
from ..security import require_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


class RefreshDataRequest(BaseModel):
    restart: bool = True
    # Opt-in: re-parse every PDF already on disk, ignoring the (path, sha256)
    # dedup in ingested_files. OFF by default — a normal Refresh only touches
    # PDFs that are new or whose sha256 changed. Enable explicitly (e.g. via
    # the CLI flag) when you want parser/ticker/date fixes to be re-applied
    # to every PDF without manually clearing the dedup table.
    force_reparse: bool = False
    # Legacy knobs retained for backward compat with older frontends; the
    # current sidebar UI no longer surfaces them. Safe to drop from new clients.
    overwrite: bool = False
    force_extract: bool = False
    skip_senate: bool = False
    # Skip the OGE Executive branch (download + ingest). Defaults to False so
    # the dashboard "Refresh data" button also populates the Executive page.
    skip_oge: bool = False


class DeployRequest(BaseModel):
    # Forwarded to deploy/deploy.sh as SKIP_FRONTEND=1. Useful for backend-only
    # hotfixes (skip the multi-minute `npm ci && npm run build`).
    skip_frontend: bool = False
    # Forwarded as SKIP_RESTART=1. Useful when you want to deploy code but
    # restart the services yourself (e.g. to drain a load balancer first).
    skip_restart: bool = False


@router.get("/refresh-data/status")
def refresh_data_status(_user: str = Depends(require_admin)) -> dict[str, object]:
    return job_manager.get_state()


@router.get("/nightly-status")
def nightly_status(_user: str = Depends(require_admin)) -> dict[str, object]:
    """When the scheduled nightly ingest last updated the data, and whether it went well."""
    from ...nightly_status import read_status

    return read_status()


@router.post("/refresh-data")
def refresh_data_start(
    payload: RefreshDataRequest,
    _user: str = Depends(require_admin),
) -> dict[str, object]:
    return job_manager.start_or_restart(
        force_reparse=payload.force_reparse,
        overwrite=payload.overwrite,
        force_extract=payload.force_extract,
        skip_senate=payload.skip_senate,
        skip_oge=payload.skip_oge,
    )


@router.post("/refresh-data/cancel")
def refresh_data_cancel(_user: str = Depends(require_admin)) -> dict[str, object]:
    return job_manager.cancel()


@router.post("/send-digest")
def send_digest(_user: str = Depends(require_admin)) -> dict[str, object]:
    """Send the 7-day digest now, on purpose.

    The sidebar offers this after a Refresh skipped the digest because one had
    just gone out. No cooldown here: pressing this button is the confirmation.
    """
    from ...notify.service import last_digest_sent_at, run_weekly_digest

    outcome = run_weekly_digest(force=True)
    return {
        "status": outcome.status,
        "message": outcome.message,
        "sent_at": last_digest_sent_at(),
    }


@router.get("/deploy/status")
def deploy_status(_user: str = Depends(require_admin)) -> dict[str, object]:
    # Same snapshot shape as refresh-data — single-slot job manager, so the
    # status endpoint is shared; clients can branch on result.scope.
    return job_manager.get_state()


@router.post("/deploy")
def deploy_start(
    payload: DeployRequest | None = None,
    _user: str = Depends(require_admin),
) -> dict[str, object]:
    payload = payload or DeployRequest()
    return job_manager.start_or_restart_deploy(
        skip_frontend=payload.skip_frontend,
        skip_restart=payload.skip_restart,
    )


@router.post("/deploy/cancel")
def deploy_cancel(_user: str = Depends(require_admin)) -> dict[str, object]:
    return job_manager.cancel()
