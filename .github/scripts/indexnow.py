"""Conservative IndexNow notifications after the actual GitHub Pages workflow.
The check mode and unit tests never contact any external service.
"""
import argparse
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

HOST = "ibizaprivatedrivers.com"
ORIGIN = "https://" + HOST
KEY = "186fb17216944c8aab8c89be4e539da4"
KEY_FILE = KEY + ".txt"
ENDPOINT = "https://api.indexnow.org/indexnow"
PAGES_WORKFLOW = 294007349
NOTIFY_WORKFLOW = 437740443
NOTIFY_PATH = ".github/workflows/indexnow.yml"
MAX_URLS = 1000


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def git(*args):
    return subprocess.check_output(["git", *args])


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path]))


def sitemap_urls(data):
    root = ET.fromstring(data)
    require(root.tag == "{http://www.sitemaps.org/schemas/sitemap/0.9}urlset", "Unexpected sitemap root")
    result = set()
    for entry in root.findall("{*}url"):
        loc = entry.find("{*}loc")
        require(loc is not None and loc.text, "Missing sitemap location")
        url = loc.text.strip()
        p = urlsplit(url)
        require(p.scheme == "https" and p.netloc == HOST and p.path.startswith("/")
                and not p.query and not p.fragment, "Unexpected sitemap URL: " + url)
        require(url not in result, "Duplicate sitemap URL: " + url)
        result.add(url)
    require(bool(result), "Empty sitemap")
    return result


def file_for(url):
    path = urlsplit(url).path.lstrip("/")
    return path + "index.html" if not path or path.endswith("/") else path


def source_for(url):
    """Resolve static HTML and explicit Jekyll Markdown permalinks."""
    direct = file_for(url)
    if Path(direct).is_file():
        return direct
    path = urlsplit(url).path.strip("/")
    for candidate in (path + ".md", path + "/index.md"):
        f = Path(candidate)
        if not path or not f.is_file():
            continue
        text = f.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            continue
        front = text.split("\n---", 1)[0]
        if any(line.startswith("permalink:") and
               line.split(":", 1)[1].strip().strip('"').strip("'") == urlsplit(url).path
               for line in front.splitlines()):
            return candidate
    return direct


def select_urls(old, current, changed, templated=()):
    # A CSS, image, analytics or verification-key change alone is not a content update.
    changed = set(changed)
    direct = {u for u in current if source_for(u) in changed}
    if any(p.startswith(("_layouts/", "_includes/", "_data/")) or p == "_config.yml"
           for p in changed):
        direct |= set(templated) & current
    return (current - old) | (old - current) | direct


def previous_deployment(runs, run_id, sha):
    # Only use successful deployments from this exact workflow and branch.
    good = sorted((r for r in runs if r.get("conclusion") == "success"
                   and r.get("head_branch") == "main"
                   and r.get("workflow_id") == PAGES_WORKFLOW),
                  key=lambda r: r["run_number"], reverse=True)
    if not good or good[0]["id"] != run_id or good[0]["head_sha"] != sha:
        return None  # stale event, or not yet visible in the API
    if len(good) < 2:
        return None  # no baseline: do not send the whole sitemap
    previous = good[1]["head_sha"]
    return previous if previous != sha else None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get(url):
    opener = urllib.request.build_opener(NoRedirect())
    req = urllib.request.Request(url, headers={"User-Agent": "IPD-IndexNow-Validation/1.0"})
    try:
        with opener.open(req, timeout=20) as r:
            require(r.geturl() == url, "Unexpected response URL")
            return r.status, r.read(4_000_001), r.headers
    except urllib.error.HTTPError as e:
        try:
            return e.code, b"", e.headers
        finally:
            e.close()


class PageMeta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.robots = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.canonicals.append(a.get("href"))
        if tag == "meta" and (a.get("name") or "").lower() in {"robots", "bingbot", "yandex"}:
            self.robots.append(a.get("content") or "")


def noindex(value):
    return bool(re.search(r"\b(?:noindex|none)\b", value, re.I))


def eligible(url, current, status, body, headers):
    if url not in current:
        return status in (404, 410)
    if status != 200:
        return False
    if len(body) > 4_000_000 or "text/html" not in headers.get("Content-Type", "").lower():
        return False
    meta = PageMeta()
    meta.feed(body.decode("utf-8", errors="replace"))
    return (meta.canonicals == [url]
            and not any(noindex(v) for v in meta.robots)
            and not noindex(headers.get("X-Robots-Tag", "")))


def payload_for(urls):
    ordered = sorted(set(urls))
    require(0 < len(ordered) <= MAX_URLS, "Unsafe notification batch size")
    require(all(urlsplit(u).scheme == "https" and urlsplit(u).netloc == HOST
                and not urlsplit(u).query and not urlsplit(u).fragment for u in ordered),
            "Unsafe notification host or URL")
    return json.dumps({"host": HOST, "key": KEY, "keyLocation": ORIGIN + "/" + KEY_FILE,
                       "urlList": ordered}).encode("utf-8")


def submit(urls):
    request = urllib.request.Request(ENDPOINT, data=payload_for(urls),
                                     headers={"Content-Type": "application/json; charset=utf-8"})
    # No redirect and no automatic retry: do not duplicate ambiguous submissions.
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as r:
        require(r.status in (200, 202), "Unexpected IndexNow response: " + str(r.status))
        print("IndexNow accepted:", r.status, "URLs:", len(urls),
              "(202 means key validation pending, not indexing)")


def check_local():
    require(Path(KEY_FILE).read_text(encoding="utf-8").strip() == KEY, "Invalid existing key")
    current = sitemap_urls(Path("sitemap.xml").read_bytes())
    priority = sitemap_urls(Path("sitemap-priority.xml").read_bytes())
    require(priority <= current, "Priority sitemap not subset")
    missing = [u for u in current if not Path(source_for(u)).is_file()]
    require(not missing, "Missing mapped source pages: " + repr(missing))
    print("OFFLINE_CHECK", len(current), "sitemap URLs;", len(priority), "priority URLs; key valid")
    return current


def notification_permitted(history, run_id, attempt, sha, repo):
    """Fail closed: only a first, unique attempt for this revision may notify.

    Deliberately do not retry an ambiguous or failed submission. GitHub run
    history is not a permanent transaction ledger; deleted history or a
    service consistency failure cannot provide an exactly-once guarantee.
    """
    if attempt != 1:
        return False
    rows = history.get("workflow_runs")
    total = history.get("total_count")
    require(isinstance(rows, list) and type(total) is int and
            0 < total == len(rows) <= 100, "Incomplete notification history")
    matches = []
    for r in rows:
        require(isinstance(r, dict), "Malformed notification history")
        if r.get("workflow_id") != NOTIFY_WORKFLOW:
            continue
        require(r.get("path") == NOTIFY_PATH and r.get("event") == "workflow_run"
                and r.get("head_branch") == "main" and r.get("head_sha") == sha
                and (r.get("repository") or {}).get("full_name") == repo
                and (r.get("head_repository") or {}).get("full_name") == repo
                and type(r.get("id")) is int
                and type(r.get("run_attempt")) is int,
                "Unexpected notification run identity")
        matches.append(r)
    own = [r for r in matches if r["id"] == run_id]
    require(len(own) == 1 and own[0]["run_attempt"] == attempt
            and own[0].get("status") == "in_progress",
            "Current notification run not verified")
    # Any other attempt (including queued, failed, cancelled or successful)
    # is ambiguous. Do not send twice, even if the earlier run failed.
    return len(matches) == 1


def check_notification_history(repo, sha):
    run_id = int(os.environ["GITHUB_RUN_ID"])
    attempt = int(os.environ["GITHUB_RUN_ATTEMPT"])
    require(run_id > 0 and attempt > 0 and
            re.fullmatch(r"[0-9a-f]{40}", sha), "Invalid notification identity")
    if attempt != 1:
        print("IndexNow dedupe: rerun blocked; review previous attempt manually")
        return False
    history = api("repos/" + repo + "/actions/runs?head_sha=" + sha
                  + "&event=workflow_run&branch=main&per_page=100")
    permitted = notification_permitted(history, run_id, attempt, sha, repo)
    if not permitted:
        print("IndexNow dedupe: another run exists for this commit; no submission")
    return permitted


def notify():
    require(os.environ.get("GITHUB_EVENT_NAME") == "workflow_run", "Not a Pages completion event")
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    run = event["workflow_run"]
    repo = os.environ["GITHUB_REPOSITORY"]
    require(run["conclusion"] == "success" and run["head_branch"] == "main"
            and run["workflow_id"] == PAGES_WORKFLOW
            and run["head_repository"]["full_name"] == repo, "Untrusted event")
    sha = run["head_sha"]
    require(git("rev-parse", "HEAD").decode().strip() == sha, "Wrong checked-out commit")
    if not check_notification_history(repo, sha):
        return
    current = check_local()
    runs = api("repos/" + repo + "/actions/workflows/" + str(PAGES_WORKFLOW)
               + "/runs?branch=main&status=success&per_page=100")["workflow_runs"]
    previous = previous_deployment(runs, run["id"], sha)
    if previous is None:
        print("No distinct verified prior deployment, or stale event: no submission")
        return
    old = sitemap_urls(git("show", previous + ":sitemap.xml"))
    changed = set(git("diff", "--name-only", "-z", previous, sha).decode().split("\0")) - {""}
    templated = {u for u in current if Path(source_for(u)).read_bytes().startswith(b"---")}
    candidates = select_urls(old, current, changed, templated)
    if not candidates:
        print("No content changes: no submission")
        return
    # Require the key and exact deployed sitemap to be available on the public host.
    status, body, _ = get(ORIGIN + "/" + KEY_FILE)
    require(status == 200 and body.decode().strip() == KEY, "Live key not verified")
    status, body, _ = get(ORIGIN + "/sitemap.xml")
    require(status == 200 and sitemap_urls(body) == current, "Live sitemap differs from deployment")
    valid = []
    for u in sorted(candidates):
        status, body, headers = get(u)
        require(status != 429 and status < 500, "Temporary HTTP failure: " + u)
        if eligible(u, current, status, body, headers):
            valid.append(u)
        else:
            print("Skipped noncanonical, redirected, noindex or unexpected URL:", status, u)
    if valid:
        # Recheck the latest successful deployment before posting.
        latest = api("repos/" + repo + "/actions/workflows/" + str(PAGES_WORKFLOW)
                     + "/runs?branch=main&status=success&per_page=100")["workflow_runs"]
        require(previous_deployment(latest, run["id"], sha) == previous,
                "Deployment changed during checks")
        # Recheck the read-only run history immediately before the only POST.
        if not check_notification_history(repo, sha):
            return
        submit(valid)
    else:
        print("No eligible URLs: no submission")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--notify", action="store_true")
    args = parser.parse_args()
    require(args.check != args.notify, "Choose exactly one mode")
    if args.check:
        check_local()
    else:
        notify()
