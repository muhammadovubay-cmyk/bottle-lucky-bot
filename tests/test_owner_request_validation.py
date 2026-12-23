"""EGA HTTP JSON so'rovlari format tekshiruvlari."""
import unittest

import security


class FakeRequest:
    def __init__(self, content_type="application/json", value=None, error=None):
        self.content_type = content_type
        self.value = value
        self.error = error

    async def json(self):
        if self.error:
            raise self.error
        return self.value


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


if __name__ == "__main__":
    unittest.main()
