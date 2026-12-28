"""EGA HTTP JSON so'rovlari format tekshiruvlari."""
import unittest

import security
from aiohttp.web_exceptions import HTTPRequestEntityTooLarge


class FakeRequest:
    def __init__(self, content_type="application/json", value=None, error=None,
                 raw=None, content_length=None):
        self.content_type = content_type
        self.value = value
        self.error = error
        self.raw = raw
        self.content_length = content_length

    async def read(self):
        if self.error:
            raise self.error
        if self.raw is not None:
            return self.raw
        import json
        return json.dumps(self.value).encode("utf-8")


class OwnerJsonRequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_accepts_json_object(self):
        request = FakeRequest(value={"hearts": 10})
        self.assertEqual(await security.read_json_object(request), {"hearts": 10})

    async def test_rejects_non_json_content_type(self):
        request = FakeRequest(content_type="text/plain", value={"hearts": 10})
        with self.assertRaisesRegex(ValueError, "Content-Type"):
            await security.read_json_object(request)

    async def test_rejects_malformed_json(self):
        request = FakeRequest(error=ValueError("invalid JSON"))
        with self.assertRaisesRegex(ValueError, "JSON formati"):
            await security.read_json_object(request)

    async def test_rejects_non_object_json(self):
        request = FakeRequest(value=[1, 2, 3])
        with self.assertRaisesRegex(ValueError, "So'rov formati"):
            await security.read_json_object(request)

    async def test_rejects_duplicate_object_keys(self):
        request = FakeRequest(raw=b'{"hearts": 1, "hearts": 999}')
        with self.assertRaisesRegex(ValueError, "JSON formati"):
            await security.read_json_object(request)

    async def test_rejects_non_standard_numeric_constants(self):
        request = FakeRequest(raw=b'{"hearts": NaN}')
        with self.assertRaisesRegex(ValueError, "JSON formati"):
            await security.read_json_object(request)

    async def test_rejects_oversized_json_body_before_read(self):
        request = FakeRequest(content_length=security.MAX_JSON_BODY_BYTES + 1)
        with self.assertRaisesRegex(ValueError, "hajmi"):
            await security.read_json_object(request)

    async def test_rejects_oversized_chunked_json_body(self):
        request = FakeRequest(raw=b" " * (security.MAX_JSON_BODY_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "hajmi"):
            await security.read_json_object(request)

    async def test_rejects_streamed_body_over_aiohttp_limit(self):
        error = HTTPRequestEntityTooLarge(
            max_size=security.MAX_JSON_BODY_BYTES,
            actual_size=security.MAX_JSON_BODY_BYTES + 1,
        )
        request = FakeRequest(error=error)
        with self.assertRaisesRegex(ValueError, "hajmi"):
            await security.read_json_object(request)

    async def test_nesting_scan_ignores_brackets_inside_escaped_strings(self):
        request = FakeRequest(raw=b'{"text":"[{{\\\"quoted\\\"}}]", "value": 1}')
        self.assertEqual(
            await security.read_json_object(request),
            {"text": "[{{\"quoted\"}}]", "value": 1},
        )

    async def test_rejects_excessively_nested_json(self):
        raw = b'{"value":' + (b"[" * 2000) + b"0" + (b"]" * 2000) + b"}"
        request = FakeRequest(raw=raw)
        with self.assertRaisesRegex(ValueError, "JSON formati"):
            await security.read_json_object(request)


if __name__ == "__main__":
    unittest.main()
