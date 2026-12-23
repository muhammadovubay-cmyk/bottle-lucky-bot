"""CSP Report-Only siyosati va frontend tashqi resurslari mosligini tekshiradi."""
import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load_csp_policy():
    tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "CSP_REPORT_ONLY"
            for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError("CSP_REPORT_ONLY topilmadi")


def parse_directives(policy):
    result = {}
    for item in policy.split(";"):
        parts = item.strip().split()
        if parts:
            result[parts[0]] = set(parts[1:])
    return result


class CSPPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = parse_directives(load_csp_policy())
        cls.html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

    def test_frontend_script_hosts_are_allowed(self):
        allowed = self.policy["script-src"]
        for host in (
            "https://telegram.org",
            "https://cdnjs.cloudflare.com",
            "https://www.youtube.com",
        ):
            with self.subTest(host=host):
                self.assertIn(host, allowed)

    def test_frontend_styles_and_font_hosts_are_allowed(self):
        self.assertIn("https://fonts.googleapis.com", self.policy["style-src"])
        self.assertIn("https://fonts.gstatic.com", self.policy["font-src"])

    def test_frontend_image_hosts_are_allowed(self):
        allowed = self.policy["img-src"]
        for host in (
            "https://t.me",
            "https://*.t.me",
            "https://i.ytimg.com",
            "https://*.ytimg.com",
            "https://cdn.jsdelivr.net",
        ):
            with self.subTest(host=host):
                self.assertIn(host, allowed)

    def test_preconnect_host_is_allowed_by_connect_src(self):
        self.assertIn('rel="preconnect" href="https://fonts.googleapis.com"', self.html)
        self.assertIn("https://fonts.googleapis.com", self.policy["connect-src"])

    def test_youtube_frames_are_allowed(self):
        allowed = self.policy["frame-src"]
        self.assertIn("https://www.youtube.com", allowed)
        self.assertIn("https://www.youtube-nocookie.com", allowed)

    def test_policy_keeps_report_only_safe_defaults(self):
        self.assertIn("object-src", self.policy)
        self.assertEqual(self.policy["object-src"], {"'none'"})
        self.assertIn("base-uri", self.policy)
        self.assertEqual(self.policy["base-uri"], {"'self'"})
        self.assertIn("'self'", self.policy["default-src"])


if __name__ == "__main__":
    unittest.main()
