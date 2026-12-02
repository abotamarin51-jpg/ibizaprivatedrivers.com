import json
import unittest
from unittest.mock import patch
import indexnow as m

A = m.ORIGIN + "/"
B = m.ORIGIN + "/ru/"
C = m.ORIGIN + "/zh/"
D = m.ORIGIN + "/old/"
H = {"Content-Type": "text/html; charset=utf-8"}


def page(url, extra=""):
    return ('<html><head><link rel="canonical" href="' + url + '">' + extra + "</head></html>").encode()


def run(i, sha, **kwargs):
    r = dict(id=i, run_number=i, head_sha=sha, conclusion="success",
             head_branch="main", workflow_id=m.PAGES_WORKFLOW)
    r.update(kwargs)
    return r


class IndexNowTests(unittest.TestCase):
    def test_existing_key_and_sitemaps_offline(self):
        with patch.object(m.urllib.request, "build_opener", side_effect=AssertionError("network forbidden")):
            self.assertTrue(m.check_local())

    def test_selection(self):
        self.assertEqual(m.select_urls({A, D}, {A, B, C}, {"ru/index.html", "assets/site.css"}), {B, C, D})
        self.assertEqual(m.select_urls({A, B}, {A, B}, {"ru/index.html"}), {B})
        self.assertEqual(m.select_urls({A, B}, {A, B}, {"assets/site.css", m.KEY_FILE}), set())
        self.assertEqual(m.select_urls({A, B}, {A, B}, {"_layouts/shared.html"}, {B}), {B})

    def test_spanish_markdown(self):
        spanish = m.ORIGIN + "/conductor-privado-ibiza/"
        self.assertEqual(m.source_for(spanish), "conductor-privado-ibiza.md")
        self.assertEqual(m.select_urls({spanish}, {spanish}, {"conductor-privado-ibiza.md"}), {spanish})
        self.assertEqual(m.select_urls({spanish}, {spanish}, {"_layouts/ipd-spanish.html"}, {spanish}), {spanish})

    def test_deployment(self):
        self.assertEqual(m.previous_deployment([run(2,"new"), run(1,"old")], 2, "new"), "old")
        self.assertIsNone(m.previous_deployment([run(2,"new"), run(1,"new")], 2, "new"))
        self.assertIsNone(m.previous_deployment([run(2,"new")], 2, "new"))
        self.assertIsNone(m.previous_deployment([run(3,"next"), run(2,"new"), run(1,"old")], 2, "new"))
        self.assertEqual(m.previous_deployment([run(2,"new"), run(1,"wrong", head_branch="draft"), run(0,"old")], 2, "new"), "old")

    def test_eligibility(self):
        self.assertTrue(m.eligible(A, {A}, 200, page(A), H))
        for status in (301, 302, 403, 404, 429, 500):
            self.assertFalse(m.eligible(A, {A}, status, page(A), H))
        self.assertFalse(m.eligible(A, {A}, 200, page(B), H))
        self.assertFalse(m.eligible(A, {A}, 200, page(A, '<meta name="robots" content="noindex">'), H))
        self.assertFalse(m.eligible(A, {A}, 200, page(A), {**H, "X-Robots-Tag": "noindex"}))
        self.assertFalse(m.eligible(A, {A}, 200, page(A, '<meta name="bingbot" content="none">'), H))
        self.assertFalse(m.eligible(A, {A}, 200, b"no canonical", H))
        self.assertTrue(m.eligible(D, {A}, 404, b"", {}))
        self.assertTrue(m.eligible(D, {A}, 410, b"", {}))
        self.assertFalse(m.eligible(D, {A}, 301, b"", {}))
        self.assertFalse(m.eligible(D, {A}, 200, page(D), H))

    def test_payload_deduplication(self):
        p = json.loads(m.payload_for([B, A, B]))
        self.assertEqual(p["urlList"], [A, B])
        self.assertEqual(p["host"], m.HOST)
        self.assertEqual(p["keyLocation"], m.ORIGIN + "/" + m.KEY_FILE)
        for urls in ([], ["https://other.invalid/"], [A + "?x=1"]):
            with self.assertRaises(RuntimeError):
                m.payload_for(urls)

    def test_sitemap_invalid(self):
        def xml(*urls):
            return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
                    "".join("<url><loc>" + u + "</loc></url>" for u in urls) + "</urlset>").encode()
        self.assertEqual(m.sitemap_urls(xml(A,B)), {A,B})
        for urls in ((), (A,A), ("http://" + m.HOST + "/",), ("https://other.invalid/",)):
            with self.assertRaises(RuntimeError):
                m.sitemap_urls(xml(*urls))

    def test_no_notification_from_push(self):
        with patch.dict(m.os.environ, {"GITHUB_EVENT_NAME": "push"}):
            with patch.object(m, "submit", side_effect=AssertionError("submission forbidden")):
                with self.assertRaises(RuntimeError):
                    m.notify()


if __name__ == "__main__":
    unittest.main()
