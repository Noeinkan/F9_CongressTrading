"""Authentication: signed httpOnly session cookie (Starlette SessionMiddleware)."""
from __future__ import annotations

import hmac

from fastapi import Request
from fastapi.exceptions import HTTPException

from ..config import app_auth_required, app_password, app_username, service_token

_SESSION_USER_KEY = "user"

# The service token opens these reads and nothing else (NOI-115 G7).
SERVICE_PATH_PREFIX = "/api/tickers/"
SERVICE_METHODS = frozenset({"GET", "HEAD"})
SERVICE_MIN_LENGTH = 32
SERVICE_USER = "service"


def validate_service_token() -> None:
    """Refuse to start with a token short enough to guess."""
    configured = service_token()
    if configured and len(configured) < SERVICE_MIN_LENGTH:
        raise ValueError(
            f"APP_SERVICE_TOKEN must be at least {SERVICE_MIN_LENGTH} characters"
        )


def service_caller(request: Request) -> str | None:
    """``SERVICE_USER`` for a valid bearer token on an allowed read, else None.

    A valid token on any other path or method is ignored, not upgraded: the
    request then needs a session like any other.
    """
    expected = service_token()
    if not expected:
        return None
    scheme, _, presented = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not presented.strip():
        return None
    if not hmac.compare_digest(presented.strip().encode("utf-8"), expected.encode("utf-8")):
        return None
    if request.method.upper() not in SERVICE_METHODS:
        return None
    if not request.url.path.startswith(SERVICE_PATH_PREFIX):
        return None
    return SERVICE_USER


def verify_credentials(username: str, password: str) -> bool:
    """The owner's email + hashed password when configured, else APP_USERNAME / APP_PASSWORD."""
    from . import owner_login

    if owner_login.enabled():
        return owner_login.verify(username, password) is not None

    expected_password = app_password()
    if not expected_password.strip():
        return True

    if not hmac.compare_digest(password.encode("utf-8"), expected_password.encode("utf-8")):
        return False

    expected_username = app_username()
    if not expected_username:
        return True

    return hmac.compare_digest(username.encode("utf-8"), expected_username.encode("utf-8"))


def login_session(request: Request, username: str) -> None:
    request.session[_SESSION_USER_KEY] = username or "dashboard"


def logout_session(request: Request) -> None:
    request.session.pop(_SESSION_USER_KEY, None)


def current_user(request: Request) -> str | None:
    """The signed-in username, or None. When auth is disabled, returns 'anonymous'.

    On the public demo the email gate (``src.demo.access.gate``) has already
    checked the visitor's session before any route runs; it leaves the verified
    address in the request scope, and that is the user.
    """
    demo_email = request.scope.get("demo_email")
    if demo_email:
        return str(demo_email)
    if not app_auth_required():
        return "anonymous"
    return request.session.get(_SESSION_USER_KEY)


def require_auth(request: Request) -> str:
    """FastAPI dependency: 401 unless authenticated (or auth disabled).

    A session comes first; the service token only counts where
    :func:`service_caller` allows it.
    """
    user = current_user(request) or service_caller(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def require_admin(request: Request) -> str:
    """Admin namespace: a signed-in session only, never the service token."""
    user = current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user
