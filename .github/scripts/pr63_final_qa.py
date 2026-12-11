"""Read-only, branch-isolated QA for the exact published and PR63 revisions.
No publication, artifact upload, external browser traffic or IndexNow.
"""
import contextlib
import functools
import hashlib
import http.server
import json
import re
import subprocess
import sys
import threading
import xml.etree.ElementTree as ET
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit
from datetime import date

BASE = "350f40537a71cf78ab08824b516b94cc353b6dfb"
HEAD = "58f37f9fb9ff34cf5ddf1bc8bc1abd5648d7b1b0"
ORIGIN = "https://ibizaprivatedrivers.com"
PAGES = {
    "index.html": ("/", "2026-09-07", "2026-12-10"),
    "multi-day-chauffeur-ibiza/index.html": ("/multi-day-chauffeur-ibiza/", "2026-09-01", "2026-12-11"),
    "fr/index.html": ("/fr/", "2026-09-20", "2026-12-11"),
    "de/index.html": ("/de/", "2026-09-20", "2026-12-11"),
    "ar/index.html": ("/ar/", "2026-09-21", "2026-12-11"),
    "services/index.html": ("/services/", "2026-09-01", "2026-12-11"),
    "services/private-driver-ibiza.html": ("/services/private-driver-ibiza.html", "2026-09-23", "2026-12-11"),
    "blog/private-driver-ibiza-usa-uk-travel-guide-2026/index.html": ("/blog/private-driver-ibiza-usa-uk-travel-guide-2026/", "2026-08-28", "2026-12-11"),
}
SITEMAPS = {"sitemap.xml": (99, 8), "sitemap-priority.xml": (33, 7)}
EXPECTED = set(PAGES) | set(SITEMAPS)
DATES = {ORIGIN + p: new for p, old, new in PAGES.values()}
DATE_RE = re.compile(r'("dateModified"\s*:\s*")([^"]+)(")')
ROW_RE = re.compile(r'<url>\s*<loc>([^<]+)</loc>\s*<lastmod>(\d{4}-\d{2}-\d{2})</lastmod>\s*</url>')
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"

def require(condition, message):
    if not condition:
        raise AssertionError(message)

def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])

def read_text(root, path):
    return (root / path).read_bytes().decode("utf-8")

def source_tree(root):
    entries = git(root, "ls-tree", "-r", "-z", "HEAD").split(b"\0")
    result = {}
    for entry in entries:
        if entry:
            meta, name = entry.split(b"\t", 1)
            result[name.decode()] = meta.decode()
    return result

def output_tree(root):
    require(root.is_dir(), f"Missing build: {root}")
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}

def compare_trees(a, b, mode):
    added = set(b) - set(a)
    removed = set(a) - set(b)
    changed = {p for p in set(a) & set(b) if a[p] != b[p]}
    print(f"{mode}: baseline={len(a)} candidate={len(b)} changed={sorted(changed)}")
    require(not added and not removed, f"Unexpected additions={sorted(added)} removals={sorted(removed)}")
    require(changed == EXPECTED, f"Unexpected differences: {sorted(changed ^ EXPECTED)}")
    print(f"PASS {mode}: {len(a)-len(changed)} unchanged files, exactly 10 authorized differences")

class PageInfo(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.canonicals = []
        self.alternates = []
        self.blocks = []
        self.current = None
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link":
            rel = (a.get("rel") or "").lower().split()
            if "canonical" in rel:
                self.canonicals.append(a.get("href"))
            if "alternate" in rel and a.get("hreflang"):
                self.alternates.append((a.get("hreflang"), a.get("href")))
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self.current = []

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.current is not None:
            self.blocks.append(json.loads("".join(self.current)))
            self.current = None

def structured_dates(node):
    if isinstance(node, dict):
        if "dateModified" in node:
            yield node["dateModified"]
        for value in node.values():
            yield from structured_dates(value)
    elif isinstance(node, list):
        for value in node:
            yield from structured_dates(value)

def check_page(a, b, path, route, old, new):
    before, after = read_text(a, path), read_text(b, path)
    require([m.group(2) for m in DATE_RE.finditer(before)] == [old], f"Old date mismatch {path}")
    require([m.group(2) for m in DATE_RE.finditer(after)] == [new], f"New date mismatch {path}")
    expected = DATE_RE.sub(lambda m: m.group(1)+new+m.group(3), before)
    require(after == expected, f"Non-date change {path}")
    x, y = PageInfo(before), PageInfo(after)
    require(x.canonicals == y.canonicals == [ORIGIN+route], f"Canonical mismatch {path}")
    require(x.alternates == y.alternates, f"hreflang changed {path}")
    require(list(structured_dates(y.blocks)) == [new], f"Invalid structured date {path}")
    print(f"PASS {path}: exact date-only update {old} -> {new}; JSON-LD, canonical, hreflang")

def sitemap_rows(source):
    root = ET.fromstring(source)
    require(root.tag == NS+"urlset", "Unexpected sitemap root")
    records = []
    for item in root:
        require(item.tag == NS+"url", "Unexpected sitemap entry")
        loc = item.findall(NS+"loc")
        modified = item.findall(NS+"lastmod")
        require(len(loc) == len(modified) == 1, "Invalid loc/lastmod cardinality")
        u, d = loc[0].text, modified[0].text
        require(u and u.startswith(ORIGIN+"/"), f"Unexpected domain: {u}")
        require(date.fromisoformat(d).isoformat() == d, f"Invalid date {d}")
        records.append((u,d))
    require(len({u for u,d in records}) == len(records), "Duplicate sitemap URLs")
    return records

def check_sitemaps(a,b):
    maps = {}
    for path, (count, num_changed) in SITEMAPS.items():
        before, after = read_text(a,path), read_text(b,path)
        old, new = sitemap_rows(before), sitemap_rows(after)
        require(len(old) == len(new) == count, f"Wrong URL count {path}")
        require([u for u,d in old] == [u for u,d in new], f"Ordered URLs changed {path}")
        require(new == [(u,DATES.get(u,d)) for u,d in old], f"Incorrect lastmod {path}")
        expected = ROW_RE.sub(lambda m: m.group(0).replace("<lastmod>"+m.group(2)+"</lastmod>", "<lastmod>"+DATES[m.group(1)]+"</lastmod>") if m.group(1) in DATES else m.group(0), before)
        require(after == expected, f"Non-date XML change {path}")
        require(sum(x != y for x,y in zip(old,new)) == num_changed, f"Unexpected lastmod count {path}")
        maps[path] = [u for u,d in new]
        print(f"PASS {path}: {count} unique ordered URLs, {num_changed} verified date updates")
    require(set(maps["sitemap-priority.xml"]) <= set(maps["sitemap.xml"]), "Priority sitemap not subset")
    return maps["sitemap.xml"]

def route_file(root, url):
    path = urlsplit(url).path.lstrip("/")
    if not path or path.endswith("/"):
        path += "index.html"
    dest = root / path
    require(dest.is_file(), f"Missing compiled route {url}: {path}")
    return dest

def validate(mode):
    a,b = (Path("baseline"),Path("candidate")) if mode == "source" else (Path("built-baseline"),Path("built-candidate"))
    if mode == "source":
        require(git(a,"rev-parse","HEAD").decode().strip() == BASE, "Wrong baseline commit")
        require(git(b,"rev-parse","HEAD").decode().strip() == HEAD, "Wrong candidate commit")
        x,y = source_tree(a),source_tree(b)
        require(len(x)==len(y)==140, "Wrong source file count")
    else:
        x,y = output_tree(a),output_tree(b)
        # Jekyll's unchanged Spanish layout appends site.github.build_revision to its stylesheet URL.
        # Verify the exact generated revision substitution, never mask arbitrary HTML differences.
        spanish = "conductor-privado-ibiza/index.html"
        old_html, new_html = read_text(a,spanish), read_text(b,spanish)
        old_revision = "/assets/css/style.css?v=" + BASE
        new_revision = "/assets/css/style.css?v=" + HEAD
        if not (old_html.count(old_revision)==1 and new_html.count(new_revision)==1
                and old_html.replace(old_revision,new_revision)==new_html):
            import difflib
            print("Unexpected compiled Spanish delta (first 40 diff lines):")
            print("\n".join(list(difflib.unified_diff(old_html.splitlines(),new_html.splitlines(),lineterm=""))[:40]))
            raise AssertionError("Spanish output differs beyond the exact expected stylesheet revision")
        require(x.get("assets/css/style.css")==y.get("assets/css/style.css") and x.get("assets/css/style.css") is not None, "Spanish stylesheet bytes changed or missing")
        # Raw Spanish hashes differ only by a proven generated cache-busting value.
        y[spanish]=x[spanish]
        print("PASS Spanish generated HTML: only exact stylesheet build_revision changed; CSS bytes identical")
    compare_trees(x,y,mode)
    for path,(route,old,new) in PAGES.items():
        check_page(a,b,path,route,old,new)
    urls = check_sitemaps(a,b)
    if mode == "build":
        for u in urls:
            before, after = route_file(a,u), route_file(b,u)
            x,y = PageInfo(before.read_text(encoding="utf-8")), PageInfo(after.read_text(encoding="utf-8"))
            require(x.canonicals==y.canonicals, f"Canonical regression {u}")
            require(y.canonicals==[u], f"Unexpected existing canonical {u}: {y.canonicals}")
            require(x.alternates==y.alternates, f"Hreflang regression {u}")
        print("PASS 99/99 compiled URL targets, canonical matches and unchanged hreflang; all JSON-LD parsed")
    print(f"PASS COMPLETE {mode.upper()} CHECKS")

class LocalHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass
    def do_POST(self):
        self.send_error(405)

@contextlib.contextmanager
def local_site(root):
    handler = functools.partial(LocalHandler, directory=str(root.resolve()))
    server = http.server.ThreadingHTTPServer(("127.0.0.1",0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

LAYOUT = """() => ({
    title: document.title,
    text: document.body.innerText,
    viewport: innerWidth,
    scroll: document.documentElement.scrollWidth,
    body: document.body.scrollWidth,
    height: document.documentElement.scrollHeight,
    elements: Array.from(document.querySelectorAll('h1,h2,main a,main button,main input,main select,header,nav')).filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden').map(e => {
      const r=e.getBoundingClientRect();
      return [e.tagName,e.textContent.trim(), ...[r.x,r.y,r.width,r.height].map(v=>Math.round(v*10)/10)];
    })
})"""

def browser_checks():
    from playwright.sync_api import sync_playwright
    cases = 0
    known_overflow = []
    known_errors = []
    with local_site(Path("built-baseline")) as a, local_site(Path("built-candidate")) as b, sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            def snapshot(origin, path, width):
                context = browser.new_context(viewport={"width":width,"height":900}, device_scale_factor=1, reduced_motion="reduce", service_workers="block", accept_downloads=False)
                errors=[]
                def guard(route):
                    req=route.request
                    u=urlsplit(req.url)
                    base=urlsplit(origin)
                    if req.method in ("GET","HEAD") and (u.scheme,u.hostname,u.port)==(base.scheme,base.hostname,base.port):
                        route.continue_()
                    else:
                        route.abort()
                context.route("**/*",guard)
                context.add_init_script("""(() => {
                    try { localStorage.setItem('ipd_google_consent_v1','denied'); } catch(e) {}
                    navigator.sendBeacon=()=>false;
                    window.open=()=>null;
                    HTMLFormElement.prototype.submit=()=>{};
                })()""")
                page=context.new_page()
                page.on("pageerror",lambda err:errors.append(str(err).replace(origin,"LOCAL")))
                try:
                    response=page.goto(origin+path,wait_until="load",timeout=20000)
                    require(response and response.status==200, f"Local browser HTTP failure {path}")
                    page.evaluate("document.fonts.ready")
                    page.wait_for_timeout(150)
                    state=page.evaluate(LAYOUT)
                    require(state["elements"] and state["text"],f"Empty browser content {path}")
                    return state, sorted(errors)
                finally:
                    context.close()
            for width in (320,375,430,1280):
                for path,_,_ in PAGES.values():
                    old,old_errors=snapshot(a,path,width)
                    new,new_errors=snapshot(b,path,width)
                    require(old==new,f"Rendered layout or visible text differs: {path} at {width}px")
                    require(old_errors==new_errors,f"JavaScript errors differ: {path} at {width}px")
                    if old["scroll"]>width+1 or old["body"]>width+1:
                        known_overflow.append((path,width,old["scroll"],old["body"]))
                    if old_errors:
                        known_errors.append((path,width,old_errors))
                    cases += 1
                    print(f"PASS equivalent local rendering {path} at {width}px")
        finally:
            browser.close()
    print("Existing baseline overflow cases (not regressions):",json.dumps(known_overflow))
    print("Existing baseline JS errors (not regressions):",json.dumps(known_errors))
    require(cases==32, "Incomplete layout matrix")
    print("PASS COMPLETE BROWSER CHECKS: 32 baseline/candidate comparisons, 64 local page loads; external requests blocked")

if __name__ == "__main__":
    require(len(sys.argv)==2 and sys.argv[1] in ("source","build","browser"), "Choose source, build or browser")
    if sys.argv[1]=="browser":
        browser_checks()
    else:
        validate(sys.argv[1])
