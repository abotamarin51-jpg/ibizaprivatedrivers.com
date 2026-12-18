"""Read-only validation of exact IPD PR69. Never deploy or forward browser traffic.
No paid runners, caches or artifact uploads. Font files remain ephemeral.
"""
from pathlib import Path
from collections import Counter
from urllib.parse import urlsplit, unquote
from urllib.request import Request, urlopen
import hashlib, json, mimetypes, os, re, subprocess, sys, tarfile
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

BASE = 'c5176984238515e520930247ea6e03531cd87173'
HEAD = '310cfce92e9f03a4a536a6a181a0608e8461582d'
TARGET = 'services/private-driver-ibiza.html'
ORIGIN = 'https://ibizaprivatedrivers.com'
KEY = 'ipd_google_consent_v1'
WORK = Path(os.environ['RUNNER_TEMP']) / 'ipd-pr69-isolated'
WORK.mkdir(exist_ok=True)
REPORT = {'base': BASE, 'head': HEAD, 'checks': [], 'browsers': [],
          'externalBrowserRequestsForwarded': 0, 'releaseApproved': False,
          'limitations': ['Linux browser engines, not native mobile apps',
                         'Google collection library blocked; not GA4 ingestion proof',
                         'Automated layout checks are not a full accessibility audit',
                         'No deployment or indexing request']}

def check(name, condition, detail=None):
    row = {'name': name, 'pass': bool(condition)}
    if detail is not None:
        row['detail'] = detail
    REPORT['checks'].append(row)
    if not condition:
        raise AssertionError(name + ': ' + str(detail))

def run(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs).strip()

def refs():
    names = ['refs/heads/main', 'refs/heads/draft/2026-12-18-ipd-itinerary-brief']
    names += ['refs/pull/%d/head' % n for n in (46, 57, 60, 61, 62, 65, 68, 69)]
    return dict((line.split()[1], line.split()[0]) for line in
                run('git', 'ls-remote', 'origin', *names).splitlines())

def soup(path):
    return BeautifulSoup(path.read_text(encoding='utf-8'), 'html.parser')

def schema(doc):
    return [json.loads(x.string or x.get_text()) for x in doc.select('script[type="application/ld+json"]')]

def sitepath(root, url):
    path = unquote(urlsplit(url).path)
    if path.endswith('/'):
        path += 'index.html'
    result = (root / path.lstrip('/')).resolve()
    if not result.is_relative_to(root.resolve()):
        raise ValueError('Path outside local site')
    return result

def sitemap(root, name):
    return [x.text for x in ET.parse(root / name).getroot().findall('{*}url/{*}loc')]

def main():
    before = refs()
    check('Exact published base', before.get('refs/heads/main') == BASE)
    check('Exact candidate branch', before.get('refs/heads/draft/2026-12-18-ipd-itinerary-brief') == HEAD)
    check('All protected refs readable', len(before) == 10, before)
    check('Exactly one changed source file', run('git', 'diff', '--name-only', BASE, HEAD) == TARGET)
    roots = {}
    for label, sha, blob in [('base', BASE, '17022cf1f1c1b1ca50e3852bd43a87e74a610173'),
                             ('candidate', HEAD, '4456d78228a8e8726e349e977e5fef0541cade97')]:
        source = WORK / label
        source.mkdir(exist_ok=True)
        archive = WORK / (label + '.tar')
        with archive.open('wb') as out:
            subprocess.run(['git', 'archive', sha], stdout=out, check=True)
        with tarfile.open(archive) as tf:
            tf.extractall(source, filter='data')
        check(label + ' source blob', run('git', 'hash-object', str(source / TARGET)) == blob)
        output = WORK / (label + '-site')
        result = subprocess.run(['jekyll', '_3.10.0_', 'build', '--safe', '--trace',
                                 '--source', str(source), '--destination', str(output)],
                                capture_output=True, text=True, timeout=180)
        print('BUILD_' + label.upper(), result.stdout, result.stderr, flush=True)
        check(label + ' Jekyll build', result.returncode == 0)
        roots[label] = output
    b, c = roots['base'], roots['candidate']
    manifests = []
    for label, root in roots.items():
        manifests.append({str(x.relative_to(root)): hashlib.sha256(x.read_bytes()).hexdigest()
                          for x in root.rglob('*') if x.is_file()})
    check('Compiled file inventory unchanged', manifests[0].keys() == manifests[1].keys())
    differences = [x for x in manifests[0] if manifests[0][x] != manifests[1][x]]
    check('Only intended compiled HTML differs', differences == [TARGET], differences)
    for name, count in [('sitemap.xml', 99), ('sitemap-priority.xml', 33)]:
        urls = sitemap(b, name)
        check(name + ' count', len(urls) == count and len(set(urls)) == count)
        check(name + ' byte unchanged', (b / name).read_bytes() == (c / name).read_bytes())
        check(name + ' all compiled targets exist', all(sitepath(c, u).is_file() for u in urls))
    for u in sitemap(c, 'sitemap.xml'):
        old, new = soup(sitepath(b, u)), soup(sitepath(c, u))
        check('SEO preserved ' + urlsplit(u).path,
              str(old.title) == str(new.title)
              and str(old.find_all('meta')) == str(new.find_all('meta'))
              and str(old.head.find_all('link')) == str(new.head.find_all('link')))
        schema(new)
    old, new = soup(b / TARGET), soup(c / TARGET)
    check('Canonical and H1 preserved', str(old.h1) == str(new.h1)
          and new.select_one('link[rel="canonical"]')['href'] == ORIGIN + '/' + TARGET)
    for attr in ('href', 'src'):
        check(attr + ' complete inventory preserved',
              Counter(x[attr] for x in old.find_all(attrs={attr: True})) ==
              Counter(x[attr] for x in new.find_all(attrs={attr: True})))
    check('Executable scripts preserved',
          [str(x) for x in old.find_all('script') if x.get('type') != 'application/ld+json'] ==
          [str(x) for x in new.find_all('script') if x.get('type') != 'application/ld+json'])
    check('No new form or input', not new.select('form,input,textarea,select'))
    graph = schema(new)[0]['@graph']
    faqs = next(x['mainEntity'] for x in graph if x['@type'] == 'FAQPage')
    visible = new.select('.faq details')
    check('Five matching visible and structured FAQs', len(faqs) == len(visible) == 5
          and all(q['name'] == el.summary.get_text(' ', strip=True)
                  and q['acceptedAnswer']['text'] == el.p.get_text(' ', strip=True)
                  for q, el in zip(faqs, visible)))
    check('Planning precedes catalogue',
          [x.get_text(strip=True) for x in new.select('main > section .eyebrow')] ==
          ['Your itinerary brief','Information to send','Private-driver options','Frequently asked questions'])
    print('BUILD_AND_STATIC_COMPLETE', json.dumps({'checks': len(REPORT['checks']),
          'compiled_files': len(manifests[1]), 'sitemap': 99, 'priority': 33}), flush=True)

    # GET only public styles/fonts before opening browsers. Never fetch collection endpoints.
    fonts = {}
    pending = [x['href'] for x in new.select('link[rel="stylesheet"][href]')
               if urlsplit(x['href']).hostname == 'fonts.googleapis.com']
    for root in (c,):
        for path in root.glob('assets/*.css'):
            pending += re.findall(r'https://fonts\.googleapis\.com/[^\s\"\')<>]+', path.read_text('utf-8'))
    seen = set()
    while pending:
        url = pending.pop()
        if url in seen:
            continue
        seen.add(url)
        host = urlsplit(url).hostname
        check('Font GET allowlist', host in ('fonts.googleapis.com','fonts.gstatic.com'))
        req = Request(url, headers={'User-Agent': 'Mozilla/5.0 Chrome/130.0.0.0 Safari/537.36'})
        with urlopen(req, timeout=30) as res:
            check('Font redirect allowlist', urlsplit(res.url).hostname in ('fonts.googleapis.com','fonts.gstatic.com'))
            data, mime = res.read(), res.headers.get_content_type()
        fonts[url] = (data, mime)
        if host == 'fonts.googleapis.com':
            pending += re.findall(r'url\([\"\']?([^\)\"\']+)', data.decode('utf-8'))
    REPORT['fontResourcesStaged'] = len(fonts)
    print('FONTS_STAGED', len(fonts), flush=True)

    with sync_playwright() as pw:
        for engine in ('chromium','firefox','webkit'):
            browser = getattr(pw, engine).launch(headless=True)
            for width in (320,375,430,1280):
                measures = {}
                for label, root in roots.items():
                    ctx = browser.new_context(viewport={'width': width, 'height': 900},
                                              service_workers='block')
                    blocked, missing, fulfilled = [], [], []
                    errors = []
                    def route_request(route):
                        url = route.request.url
                        if url in fonts:
                            data, mime = fonts[url]
                            route.fulfill(status=200, body=data, content_type=mime,
                                          headers={'Access-Control-Allow-Origin': '*'})
                            fulfilled.append(url)
                        elif urlsplit(url).netloc == 'ibizaprivatedrivers.com' and route.request.method == 'GET':
                            path = sitepath(root, url)
                            if path.is_file():
                                mime = mimetypes.guess_type(str(path))[0] or 'application/octet-stream'
                                route.fulfill(status=200, body=path.read_bytes(), content_type=mime)
                                fulfilled.append(url)
                            else:
                                missing.append(url)
                                route.abort()
                        else:
                            blocked.append(url)
                            route.abort('blockedbyclient')
                    ctx.route('**/*', route_request)
                    page = ctx.new_page()
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.goto(ORIGIN + '/' + TARGET, wait_until='networkidle', timeout=30000)
                    page.evaluate('document.fonts.ready')
                    for image in page.locator('img').all():
                        image.scroll_into_view_if_needed()
                    page.wait_for_function('Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)')
                    page.evaluate('window.scrollTo(0,0)')
                    check('No missing original resources ' + label + engine + str(width), not missing, missing)
                    check('All styles loaded ' + label + engine + str(width),
                          page.evaluate('Array.from(document.querySelectorAll("link[rel=stylesheet]")).every(x => !!x.sheet)'))
                    font_status = page.evaluate('Array.from(document.fonts).map(f=>({family:f.family,status:f.status}))')
                    check('Original fonts loaded ' + label + engine + str(width),
                          any('Manrope' in f['family'] and f['status'] == 'loaded' for f in font_status)
                          and any('Cormorant' in f['family'] and f['status'] == 'loaded' for f in font_status), font_status)
                    check('Five FAQs and 13 cards ' + label + engine + str(width),
                          page.locator('.faq details').count() == 5 and page.locator('section.dark a.service').count() == 13)
                    if label == 'candidate':
                        check('Eight template lines ' + engine + str(width),
                              len(page.locator('main > section').nth(1).locator('.prose > p').nth(1).inner_text().splitlines()) == 8)
                        # innerText applies the existing CSS text-transform: uppercase.
                        # Assert the exact DOM copy AND its intended rendered transform.
                        cta = page.locator('header.hero .actions a').first
                        cta_dom = (cta.text_content() or '').strip()
                        cta_rendered = cta.inner_text().strip()
                        cta_transform = cta.evaluate('(el) => getComputedStyle(el).textTransform')
                        check('Itinerary CTA ' + engine + str(width),
                              cta_dom == 'Discuss my Ibiza itinerary',
                              {'dom': cta_dom, 'rendered': cta_rendered, 'textTransform': cta_transform})
                        check('Itinerary CTA uppercase rendering ' + engine + str(width),
                              cta_transform == 'uppercase' and cta_rendered == 'DISCUSS MY IBIZA ITINERARY',
                              {'rendered': cta_rendered, 'textTransform': cta_transform})
                    for idx in range(5):
                        item = page.locator('.faq details').nth(idx)
                        item.locator('summary').focus()
                        page.keyboard.press('Enter')
                        check('FAQ opens ' + label + engine + str(width) + str(idx), item.get_attribute('open') is not None)
                        page.keyboard.press('Space')
                        check('FAQ closes ' + label + engine + str(width) + str(idx), item.get_attribute('open') is None)
                    # No external navigation; real click handlers still run and enqueue commands.
                    page.evaluate('''document.addEventListener('click', e => {
                      const a=e.target.closest('a[href]');
                      if(a && /^(https?:|tel:|mailto:|whatsapp:)/i.test(a.getAttribute('href'))) e.preventDefault();
                    }, true)''')
                    contacts = ['header.hero .actions a[href*="wa.me"]',
                                'header.hero .actions a[href^="tel:"]', 'footer a[href^="mailto:"]']
                    def events():
                        return page.evaluate('Array.from(window.dataLayer||[]).map(x=>Array.from(x)).filter(x=>x[0]==="event")')
                    for selector in contacts:
                        page.locator(selector).first.click(force=True)
                    check('No contact commands without consent ' + label + engine + str(width), not events())
                    check('No Google tag before consent ' + label + engine + str(width),
                          not page.locator('#ipd-google-tag').count())
                    page.locator('[data-consent="granted"]').click()
                    for selector in contacts:
                        page.locator(selector).first.click(force=True)
                    names = [e[1] for e in events()]
                    check('Consented contact commands ' + label + engine + str(width),
                          names.count('page_view') == 1 and all(names.count(x) == 1 for x in
                          ['whatsapp_click','phone_click','email_click']), names)
                    check('No raw contact URLs in command params ' + label + engine + str(width),
                          all('link_url' not in e[2] for e in events()))
                    count = len(events())
                    page.evaluate('(key)=>{localStorage.setItem(key,"denied");window.ipdAnalytics.setConsent("denied")}', KEY)
                    for selector in contacts:
                        page.locator(selector).first.click(force=True)
                    check('Withdrawal stops contact commands ' + label + engine + str(width), len(events()) == count)
                    page.locator('a.skip').focus()
                    page.keyboard.press('Enter')
                    check('Keyboard skip link ' + label + engine + str(width), page.evaluate('location.hash') == '#content')
                    overflow = page.evaluate('Math.max(document.documentElement.scrollWidth,document.body.scrollWidth)-innerWidth')
                    measures[label] = overflow
                    check('No page JS exceptions ' + label + engine + str(width), not errors, errors)
                    check('Only Google library blocked ' + label + engine + str(width),
                          all(urlsplit(x).hostname == 'www.googletagmanager.com' for x in blocked), blocked)
                    row = {'engine':engine,'version':browser.version,'width':width,'variant':label,
                           'overflowPixels':overflow,'fulfilledLocally':len(fulfilled),
                           'blockedExternal':len(blocked),'missingResources':len(missing),'jsExceptions':errors}
                    REPORT['browsers'].append(row)
                    print('BROWSER_CASE', json.dumps(row), flush=True)
                    ctx.close()
                check('No horizontal overflow regression ' + engine + str(width),
                      measures['candidate'] <= max(1, measures['base']), measures)
            browser.close()
    check('Protected and published refs unchanged after QA', refs() == before)
    REPORT['passed'] = sum(x['pass'] for x in REPORT['checks'])
    REPORT['failed'] = sum(not x['pass'] for x in REPORT['checks'])
    REPORT['completedBrowserCases'] = len(REPORT['browsers'])
    REPORT['compiledSiteTargets'] = 99
    REPORT['priorityTargets'] = 33
    print('PR69_RESULT', json.dumps(REPORT, ensure_ascii=False), flush=True)
    summary = Path(os.environ['GITHUB_STEP_SUMMARY'])
    summary.write_text('# PR69 isolated validation\n\n' +
        'Exact candidate: `' + HEAD + '`\n\n' +
        f"Checks passed: {REPORT['passed']}; failed: {REPORT['failed']}. " +
        f"Browser cases: {len(REPORT['browsers'])}. Both Jekyll builds completed; 99/33 URLs retained.\n\n" +
        'All browser requests fulfilled locally or aborted. Google library blocked. ' +
        'No deployment, IndexNow, messages, paid runner, cache, artifact upload or publication approval.\n', encoding='utf-8')

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        REPORT['error'] = repr(exc)
        print('PR69_FAILED', json.dumps(REPORT, ensure_ascii=False), flush=True)
        raise
