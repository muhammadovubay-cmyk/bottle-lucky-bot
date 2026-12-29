"""Small request-origin validation helpers used at browser boundaries."""
import json
from aiohttp.web_exceptions import HTTPRequestEntityTooLarge
from urllib.parse import urlsplit

MAX_JSON_BODY_BYTES = 16 * 1024
MAX_JSON_NESTING = 64


def _validate_json_nesting(raw_text):
    """Reject excessive container nesting before invoking the JSON decoder."""
    depth = 0
    in_string = False
    escaped = False
    for char in raw_text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_JSON_NESTING:
                raise ValueError("JSON ichma-ichligi juda katta")
        elif char in "]}":
            depth -= 1


def _reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON kaliti takrorlangan")
        result[key] = value
    return result


def _reject_json_constant(value):
    raise ValueError("JSON son qiymati standartga mos emas")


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
    """Read a small strict JSON object and normalize client errors to ValueError."""
    if getattr(request, "content_type", "").lower() != "application/json":
        raise ValueError("Content-Type application/json bo'lishi kerak")
    content_length = getattr(request, "content_length", None)
    if content_length is not None and content_length > MAX_JSON_BODY_BYTES:
        raise ValueError("JSON so'rovi hajmi juda katta")
    try:
        raw = await request.read()
        if len(raw) > MAX_JSON_BODY_BYTES:
            raise ValueError("JSON so'rovi hajmi juda katta")
        raw_text = raw.decode("utf-8")
        _validate_json_nesting(raw_text)
        data = json.loads(
            raw_text,
            object_pairs_hook=_reject_duplicate_json_keys,
            parse_constant=_reject_json_constant,
        )
    except HTTPRequestEntityTooLarge as exc:
        raise ValueError("JSON so'rovi hajmi juda katta") from exc
    except ValueError as exc:
        if str(exc) == "JSON so'rovi hajmi juda katta":
            raise
        raise ValueError("JSON formati noto'g'ri") from exc
    except (UnicodeError, TypeError, AttributeError, RecursionError) as exc:
        raise ValueError("JSON formati noto'g'ri") from exc
    if not isinstance(data, dict):
        raise ValueError("So'rov formati noto'g'ri")
    return data
