"""QA rehearsal only. No commit/push/deploy/GA/IndexNow; never imports live scripts."""
from __future__ import annotations
import hashlib, json, mimetypes, shutil, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit, unquote
from html.parser import HTMLParser
import prepare_release_dates as m

ROOT=Path.cwd()
CAND=ROOT/'candidate'
COPY=ROOT/'dated-rehearsal'
RESULT=ROOT/'qa-results'
DATE='2026-12-12'  # Hypothetical rehearsal date, NOT an assertion of publication.
EXPECTED=set(m.PAGES)|set(m.SITEMAPS)
TOOL_HASH='7035e6b370bc44c3a4c82203f6e62b6f8d475becb5e48ea3ee5e154353251323'

def check(ok,msg):
    if not ok: raise AssertionError(msg)

def hashes(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file() and '.git' not in p.relative_to(root).parts}

def run(*args, cwd=None):
    return subprocess.check_output(args,cwd=cwd,stderr=subprocess.STDOUT,text=True)

def source():
    check(hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()==TOOL_HASH,'Date tool differs from delivered version')
    check(run('git','rev-parse','HEAD',cwd=CAND).strip()==m.HEAD,'Wrong candidate')
    check(run('git','rev-parse',m.BASE,cwd=CAND).strip()==m.BASE,'Missing baseline')
    before=hashes(CAND)
    check(len(before)==140,'Unexpected candidate file count')
    RESULT.mkdir(exist_ok=True)
    output=ROOT/'rehearsal-review'
    print(run(sys.executable,str(Path(m.__file__).resolve()),'--repo',str(CAND),'--release-date',DATE,'--output',str(output)))
    patch=output/'REVIEW_ONLY_PR66_dates.patch'
    manifest=json.loads((output/'manifest.json').read_text())
    check(manifest['candidate']==m.HEAD and manifest['base']==m.BASE,'Manifest refs changed')
    check({f['path'] for f in manifest['files']}==EXPECTED,'Unexpected manifest files')
    check(hashes(CAND)==before and not run('git','status','--porcelain',cwd=CAND).strip(),'Generator changed clean candidate')
    # Exercise fail-closed checks against actual Git data, not mocked revisions.
    sentinel=CAND/'qa-dirty-sentinel.txt'
    sentinel.write_text('Synthetic temporary sentinel; removed in finally.')
    try:
        try: m.plan(CAND,DATE)
        except m.ValidationError: pass
        else: raise AssertionError('Dirty source accepted')
    finally: sentinel.unlink()
    run('git','checkout','--detach',m.BASE,cwd=CAND)
    try:
        try: m.plan(CAND,DATE)
        except m.ValidationError: pass
        else: raise AssertionError('Wrong HEAD accepted')
    finally: run('git','checkout','--detach',m.HEAD,cwd=CAND)
    check(hashes(CAND)==before and not run('git','status','--porcelain',cwd=CAND).strip(),'Temporary negative tests altered candidate')
    shutil.copytree(CAND,COPY,ignore=shutil.ignore_patterns('.git'))
    run('git','apply','--check',str(patch),cwd=COPY)
    run('git','apply',str(patch),cwd=COPY)
    after=hashes(COPY)
    check(set(before)==set(after),'Files added or deleted')
    check({p for p in before if before[p]!=after[p]}==EXPECTED,'Unexpected source date patch scope')
    for item in manifest['files']:
        p=item['path'];check(before[p]==item['before_sha256'] and after[p]==item['after_sha256'],'Manifest hash mismatch '+p)
    run('git','apply','--reverse','--check',str(patch),cwd=COPY)
    run('git','apply','--reverse',str(patch),cwd=COPY)
    check(hashes(COPY)==before,'Reverse patch did not restore all 140 files')
    run('git','apply',str(patch),cwd=COPY)
    report={'stage':'source','simulation_date':DATE,'production_release_date':None,'candidate':m.HEAD,'base':m.BASE,
            'source_files':140,'modified_files':11,'unchanged_files':129,'page_dates':9,'general_sitemap_dates':9,
            'priority_sitemap_dates':8,'original_checkout_unchanged':True,'date_layer_reversible':True,
            'wrong_head_rejected':True,'dirty_checkout_rejected':True,'patch_sha256':hashlib.sha256(patch.read_bytes()).hexdigest(),
            'manifest':manifest,'release_ready':False}
    (RESULT/'source.json').write_text(json.dumps(report,indent=2))
    print('PASS_REAL_SOURCE',json.dumps({k:v for k,v in report.items() if k!='manifest'}))

class Meta(HTMLParser):
    def __init__(self,text):
        super().__init__(convert_charrefs=True);self.canonical=[];self.alt=[];self.blocks=[];self.buf=None;self.feed(text);self.close()
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='link':
            rel=(a.get('rel') or '').split()
            if 'canonical' in rel:self.canonical.append(a.get('href'))
            if 'alternate' in rel and a.get('hreflang'):self.alt.append((a['hreflang'],a.get('href')))
        if tag=='script' and a.get('type')=='application/ld+json':self.buf=[]
    def handle_data(self,data):
        if self.buf is not None:self.buf.append(data)
    def handle_endtag(self,tag):
        if tag=='script' and self.buf is not None:self.blocks.append(json.loads(''.join(self.buf)));self.buf=None

def route_file(root,url):
    p=urlsplit(url).path.lstrip('/')
    return root/(p+'index.html' if not p or p.endswith('/') else p)

def build():
    a,b=ROOT/'built-original',ROOT/'built-dated'
    x,y=hashes(a),hashes(b)
    expected={('conductor-privado-ibiza/index.html' if p=='conductor-privado-ibiza.md' else p) for p in EXPECTED}
    check(set(x)==set(y) and len(x)==131,'Unexpected compiled file set')
    check({p for p in x if x[p]!=y[p]}==expected,'Unexpected compiled changes')
    report=json.loads((RESULT/'source.json').read_text())
    for item in report['manifest']['files']:
        p=item['path'];built='conductor-privado-ibiza/index.html' if p=='conductor-privado-ibiza.md' else p
        old,new=(a/built).read_text(),(b/built).read_text()
        if p in m.PAGES:
            revised,_=m.page_update(old,m.PAGES[p],DATE)
        else:
            count,targets=m.SITEMAPS[p];revised,_=m.sitemap_update(old,DATE,count,targets)
        check(revised==new,'Compiled non-date difference '+built)
    for f,(count,_) in m.SITEMAPS.items():
        old=m.sitemap_rows((a/f).read_text(),count);new=m.sitemap_rows((b/f).read_text(),count)
        check([u for u,d in old]==[u for u,d in new],'Compiled URLs changed')
        for url,date in new:
            p,q=route_file(a,url),route_file(b,url)
            check(p.is_file() and q.is_file(),'Missing compiled URL '+url)
            before,after=Meta(p.read_text()),Meta(q.read_text())
            check(before.canonical==after.canonical==[url],'Canonical changed '+url)
            check(before.alt==after.alt,'hreflang changed '+url)
    report={'stage':'build','files':131,'changed_date_only':11,'unchanged':120,'general_urls':99,'priority_urls':33,
            'canonical_hreflang_preserved':True,'jsonld_parsed':True,'release_ready':False}
    (RESULT/'build.json').write_text(json.dumps(report,indent=2));print('PASS_DATED_BUILDS',json.dumps(report))

SNAPSHOT="""() => ({title:document.title,text:document.body.innerText,
  links:Array.from(document.querySelectorAll('a[href]')).map(e=>[e.getAttribute('href'),e.textContent.trim()]),
  width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,
  elements:Array.from(document.querySelectorAll('h1,h2,main a,main button,main input,main select,header,nav')).filter(e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden').map(e=>{let r=e.getBoundingClientRect();return [e.tagName,e.textContent.trim(),...[r.x,r.y,r.width,r.height].map(v=>Math.round(v*10)/10)];})})"""

def browser():
    from playwright.sync_api import sync_playwright
    comparisons=0;blocked=0;overflow=[];existing_errors=[]
    with sync_playwright() as pw:
        br=pw.chromium.launch()
        try:
            def snapshot(root,path,width):
                nonlocal blocked
                ctx=br.new_context(viewport={'width':width,'height':900},service_workers='block',accept_downloads=False,reduced_motion='reduce')
                def guard(route):
                    nonlocal blocked
                    u=urlsplit(route.request.url)
                    if u.scheme=='https' and u.hostname=='ibizaprivatedrivers.com' and route.request.method in ('GET','HEAD'):
                        p=unquote(u.path).lstrip('/')
                        if not p or p.endswith('/'):p+='index.html'
                        f=(root/p).resolve()
                        if f.is_relative_to(root) and f.is_file():
                            route.fulfill(status=200,content_type=mimetypes.guess_type(str(f))[0] or 'application/octet-stream',body=f.read_bytes());return
                        route.fulfill(status=404,content_type='text/plain',body='Missing isolated resource');return
                    blocked+=1;route.abort()
                ctx.route('**/*',guard);ctx.route_web_socket('**/*',lambda ws:ws.close())
                ctx.add_init_script("try { localStorage.setItem('ipd_google_consent_v1','denied'); } catch(e) {}")
                page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                try:
                    response=page.goto(m.ORIGIN+path,wait_until='load')
                    check(response is not None and response.status==200,'Local page failed')
                    page.evaluate('document.fonts.ready');page.wait_for_timeout(120)
                    return page.evaluate(SNAPSHOT),sorted(errors)
                finally:ctx.close()
            for path in m.PAGES.values():
                for width in (320,375,430,1280):
                    old,oe=snapshot((ROOT/'built-original').resolve(),path,width)
                    new,ne=snapshot((ROOT/'built-dated').resolve(),path,width)
                    check(old==new,'Visible text/link/layout changed '+path+' '+str(width))
                    check(oe==ne,'New JavaScript error '+path)
                    if old['width']>width+1:overflow.append([path,width,old['width']])
                    if oe:existing_errors.append([path,width,oe])
                    comparisons+=1
        finally:br.close()
    check(comparisons==36,'Incomplete browser matrix')
    report={'stage':'browser','comparisons':comparisons,'local_page_loads':72,'external_requests_forwarded':0,
            'blocked_requests':blocked,'baseline_overflow':overflow,'baseline_page_errors':existing_errors,
            'engine':'Chromium','real_devices_tested':False,'release_ready':False}
    (RESULT/'browser.json').write_text(json.dumps(report,indent=2));print('PASS_DATED_BROWSER',json.dumps(report))

if __name__=='__main__': {'source':source,'build':build,'browser':browser}[sys.argv[1]]()
