"""Small request-origin validation helpers used at browser boundaries."""
from urllib.parse import urlsplit


def _normalized_origin(value):
    if not isinstance(value, str) or not value or len(value) > 2048:
        return None
    try:
        parsed = urlsplit(value)
        scheme = parsed.scheme.lower()
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        return None
    if (
        scheme not in ("http", "https")
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        return None
    if port == (443 if scheme == "https" else 80):
        port = None
    return scheme, host, port


def websocket_origin_allowed(origin, app_url, dev=False):
    """Allow only the configured app origin; DEV also permits local browser origins."""
    actual = _normalized_origin(origin)
    if actual is None:
        return False

    try:
        app = urlsplit(app_url)
        expected_scheme = app.scheme.lower()
        expected_host = (app.hostname or "").lower()
        expected_port = app.port
    except (TypeError, ValueError):
        return False

    if expected_port == (443 if expected_scheme == "https" else 80):
        expected_port = None
    if expected_scheme in ("http", "https") and expected_host:
        if actual == (expected_scheme, expected_host, expected_port):
            return True

    if dev:
        scheme, host, _port = actual
        return scheme in ("http", "https") and host in ("localhost", "127.0.0.1", "::1")
    return False

async def read_json_object(request):
    """Read a JSON object and normalize client format errors to ValueError (HTTP 400)."""
    if getattr(request, "content_type", "").lower() != "application/json":
        raise ValueError("Content-Type application/json bo'lishi kerak")
    try:
        data = await request.json()
    except (ValueError, UnicodeError) as exc:
        raise ValueError("JSON formati noto'g'ri") from exc
    if not isinstance(data, dict):
        raise ValueError("So'rov formati noto'g'ri")
    return data
