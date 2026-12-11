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


    def test_notification_history(self):
        repo = "owner/repo"
        sha = "a" * 40
        def attempt(i, **kwargs):
            row = dict(id=i, workflow_id=m.NOTIFY_WORKFLOW, path=m.NOTIFY_PATH,
                       event="workflow_run", head_branch="main", head_sha=sha,
                       repository={"full_name":repo}, head_repository={"full_name":repo},
                       run_attempt=1, status="in_progress", conclusion=None)
            row.update(kwargs)
            return row
        def history(*rows):
            return {"total_count":len(rows), "workflow_runs":list(rows)}
        own = attempt(12)
        self.assertTrue(m.notification_permitted(history(own),12,1,sha,repo))
        self.assertTrue(m.notification_permitted(history(own,dict(id=20,workflow_id=999)),12,1,sha,repo))
        for status, conclusion in (("completed","success"),("completed","failure"),
                                  ("completed","cancelled"),("queued",None),("in_progress",None)):
            with self.subTest(status=status,conclusion=conclusion):
                self.assertFalse(m.notification_permitted(history(own,attempt(11,status=status,conclusion=conclusion)),12,1,sha,repo))
        self.assertFalse(m.notification_permitted(history(own,attempt(13)),12,1,sha,repo))
        self.assertFalse(m.notification_permitted(history(own),12,2,sha,repo))
        for bad in (history(), history(attempt(11)), history(attempt(12,head_sha="b"*40)),
                    history(attempt(12,path="other.yml")), history(attempt(12,head_branch="draft")),
                    history(attempt(12,head_repository={"full_name":"other/repo"})),
                    history(attempt(12,run_attempt=2)), history(attempt(12,status="queued")),
                    {"total_count":101,"workflow_runs":[own]}, history(own,own), {}):
            with self.subTest(bad=bad):
                with self.assertRaises(RuntimeError):
                    m.notification_permitted(bad,12,1,sha,repo)

    def test_dedupe_gate_blocks_before_network_or_payload(self):
        import tempfile
        from pathlib import Path
        repo = "owner/repo"
        sha = "a" * 40
        trigger = dict(conclusion="success",head_branch="main",workflow_id=m.PAGES_WORKFLOW,
                       head_repository={"full_name":repo},head_sha=sha,id=42)
        with tempfile.TemporaryDirectory() as tmp:
            event = Path(tmp)/"event.json"
            event.write_text(json.dumps({"workflow_run":trigger}))
            env = dict(GITHUB_EVENT_NAME="workflow_run",GITHUB_EVENT_PATH=str(event),
                       GITHUB_REPOSITORY=repo,GITHUB_RUN_ID="12",GITHUB_RUN_ATTEMPT="2")
            with patch.dict(m.os.environ,env), patch.object(m,"git",return_value=sha.encode()), \
                    patch.object(m,"api",side_effect=AssertionError("API forbidden on rerun")), \
                    patch.object(m,"check_local",side_effect=AssertionError("must stop before checks")), \
                    patch.object(m,"submit",side_effect=AssertionError("submission forbidden")):
                m.notify()
            own = dict(id=12,workflow_id=m.NOTIFY_WORKFLOW,path=m.NOTIFY_PATH,event="workflow_run",
                       head_branch="main",head_sha=sha,repository={"full_name":repo},
                       head_repository={"full_name":repo},run_attempt=1,status="in_progress")
            with patch.dict(m.os.environ,{**env,"GITHUB_RUN_ATTEMPT":"1"}), \
                    patch.object(m,"git",return_value=sha.encode()), \
                    patch.object(m,"api",return_value={"total_count":2,"workflow_runs":[own,dict(own,id=11,status="completed")]}), \
                    patch.object(m,"check_local",side_effect=AssertionError("must stop before checks")), \
                    patch.object(m,"submit",side_effect=AssertionError("submission forbidden")):
                m.notify()
            with patch.dict(m.os.environ,{**env,"GITHUB_RUN_ATTEMPT":"1"}), \
                    patch.object(m,"git",return_value=sha.encode()), \
                    patch.object(m,"api",side_effect=RuntimeError("history unavailable")), \
                    patch.object(m,"submit",side_effect=AssertionError("submission forbidden")):
                with self.assertRaises(RuntimeError):
                    m.notify()

if __name__ == "__main__":
    unittest.main()
