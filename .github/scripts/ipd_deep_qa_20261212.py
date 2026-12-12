"""QA only. Builds temporary candidates; every browser request is fulfilled locally or aborted.
The only Google HTTP request allowed outside the browser is a GET of the public tag library.
No collection requests, deployments, indexing, messages, customer data or GA4 writes.
"""
import collections, hashlib, json, mimetypes, re, shutil, subprocess, sys, tempfile
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote
BASE='accb7ce9415d4a1c85b2f62892262bf302689cc5'
P61='d67fccc88ecdd1283dbce011c68df133d43488db'
P62='ed45fb14dab4d1bd425920d660749be120355d4e'
P66='ca6b34c49c7ac20027b3bff54942036a95f89488'
OLD='350f40537a71cf78ab08824b516b94cc353b6dfb'
CONTROL='46b2623b3683412bf7d25ae742d81d338b82bc11'
ORIGIN='https://ibizaprivatedrivers.com'
TAG='https://www.googletagmanager.com/gtag/js?id=G-BB9SWKE384'
KEY='ipd_google_consent_v1'
MARK='IPD_SYNTHETIC_PRIVATE'
QUERY='?email='+MARK+'%40example.invalid&message='+MARK+'&utm_source=ipd_qa&utm_medium=email&utm_campaign=ipd_2027#'+MARK
ROOT=Path.cwd()
REPORT=Path('qa-results');REPORT.mkdir(exist_ok=True)
sys.path.insert(0,str(ROOT/'control/.github/preparation/ipd-20261212'))
from prepare import prepare, hashes, PATHS, show
PATTERN=re.compile(r'<!-- GOOGLE ANALYTICS \+ CONSENT MODE -->\s*<script>\s*window\.dataLayer[\s\S]*?</script>\s*<script async src="https://www\.googletagmanager\.com/gtag/js\?id=G-BB9SWKE384"></script>')

def git(*args):return subprocess.check_output(['git',*args],text=True).strip()
def replace_head(text):
    if 'www.googletagmanager.com/gtag/js' not in text:return text
    text,n=PATTERN.subn('<script src="/assets/ipd-analytics-bootstrap.js"></script>',text)
    assert n==1 and 'www.googletagmanager.com/gtag/js' not in text
    return text

def merge_text(ours,base,theirs):
    with tempfile.TemporaryDirectory() as td:
        names=[]
        for name,value in [('ours',ours),('base',base),('theirs',theirs)]:
            p=Path(td)/name;p.write_text(value,encoding='utf-8');names.append(str(p))
        r=subprocess.run(['git','merge-file','-p',*names],text=True,capture_output=True)
        assert r.returncode==0, 'Unresolved combination; no originals changed: '+r.stderr
        return r.stdout

def materialize():
    base=ROOT/'baseline'; control=ROOT/'control'
    assert git('-C',str(base),'rev-parse','HEAD')==BASE
    assert git('-C',str(control),'rev-parse','HEAD')==CONTROL
    prepare(base,ROOT/'privacy','privacy')
    shutil.copytree(ROOT/'privacy',ROOT/'combined')
    comb=ROOT/'combined'
    for path in PATHS:
        (comb/path).write_text(replace_head(show(base,P66,path)),encoding='utf-8')
    (comb/'contact/index.html').write_text(replace_head(show(base,P61,'contact/index.html')),encoding='utf-8')
    current=(ROOT/'privacy/analytics.js').read_text(encoding='utf-8')
    combined=merge_text(current,show(base,BASE,'analytics.js'),show(base,P61,'analytics.js'))
    (comb/'analytics.js').write_text(combined,encoding='utf-8')
    path='multi-day-chauffeur-ibiza/index.html'
    combined=merge_text(show(base,P66,path),show(base,OLD,path),show(base,P62,path))
    assert '"dateModified":"2026-12-11"' in combined
    assert 'Continue to WhatsApp' in combined and 'Weekly &amp; Monthly Driver' in combined
    (comb/path).write_text(replace_head(combined),encoding='utf-8')
    for path in ['privacy/index.html','llms.txt','llms-full.txt']:
        (comb/path).write_text(replace_head(show(base,P62,path)),encoding='utf-8')
    for folder in ['privacy','combined']:
        for path in ['sitemap.xml','sitemap-priority.xml','robots.txt']:
            assert (ROOT/folder/path).read_bytes()==(base/path).read_bytes()
    source=hashes(base); target=hashes(comb)
    assert set(target)-set(source)=={'assets/ipd-analytics-bootstrap.js'}
    assert not(set(source)-set(target))
    print('PASS COMBINED: temporary #60/#61/#62/#65/#66 candidate; protected refs unmodified; no added page URLs')
    (REPORT/'candidate-hashes.json').write_text(json.dumps({'base':BASE,'inputs':[P61,P62,P66,CONTROL],'combined':target},indent=2))
    js=r"""const fs=require('fs'),assert=require('assert').strict;
const s=fs.readFileSync('combined/analytics.js','utf8');new Function(s);
const a=s.indexOf('  function serviceIntentForPath()'),b=s.indexOf('  function addWhatsAppFloat()',a);
const win={location:{pathname:'/'}};const doc={documentElement:{lang:'en'}};
const api=new Function('window','document',s.slice(a,b)+';return {msg:whatsappMessageForIntent,url:whatsappUrlForPath};')(win,doc);
const keys=['general_private_transport','private_driver','private_transfer','private_taxi_alternative','airport_transfer','private_aviation','chauffeur','multi_day_chauffeur','villa_transfer','yacht_marina','hotel_transfer','nightlife','mercedes_v_class','b2b_international','international_client'];
let count=0;
for(const lang of ['en','es','fr','de','ar']){doc.documentElement.lang=lang;for(const k of keys){let m=api.msg(k);assert(m&&!m.includes('undefined'));if(k!=='general_private_transport')assert.notEqual(m,api.msg('general_private_transport'));count++;}}
const paths=[...fs.readFileSync('combined/sitemap.xml','utf8').matchAll(/<loc>https:\/\/ibizaprivatedrivers\.com([^<]*)<\/loc>/g)].map(m=>m[1]);
assert.equal(paths.length,99);for(const path of paths){win.location.pathname=path;assert(api.url().startsWith('https://wa.me/34613756211?text='));}
console.log('PASS TEMPLATE COMBINATION: '+count+' templates, '+paths.length+' routes');"""
    (REPORT/'templates.js').write_text(js)
    subprocess.run(['node',str(REPORT/'templates.js')],check=True)

def static():
    from verify import Meta
    base=ROOT/'built-baseline'
    u=ET.parse(base/'sitemap.xml').getroot().findall('{*}url/{*}loc')
    assert len(u)==99
    for folder in ['built-privacy','built-combined']:
        dst=ROOT/folder
        for f,n in [('sitemap.xml',99),('sitemap-priority.xml',33)]:
            assert (dst/f).read_bytes()==(base/f).read_bytes()
            assert len(ET.parse(dst/f).getroot().findall('{*}url/{*}loc'))==n
        for loc in u:
            p=urlsplit(loc.text).path.lstrip('/')
            if not p or p.endswith('/'):p+='index.html'
            x,y=Meta((base/p).read_text()),Meta((dst/p).read_text())
            assert x.canonical==y.canonical==[loc.text],(folder,p)
            assert x.alt==y.alt,(folder,p)
            assert len(x.blocks)==len(y.blocks),(folder,p)
        print('PASS BUILT',folder,'99 routes and 33 priorities; canonical/hreflang preserved; JSON-LD parseable')

def download_tag():
    req=urllib.request.Request(TAG,headers={'User-Agent':'IPD-Isolated-Privacy-QA/1.0'})
    with urllib.request.urlopen(req,timeout=30) as r:
        assert r.status==200 and urlsplit(r.geturl()).hostname=='www.googletagmanager.com'
        data=r.read(3_000_001)
    assert 50000<len(data)<3000000
    assert b'G-BB9SWKE384' in data
    Path('public-google-tag.js').write_bytes(data)
    result={'fetchedAt':datetime.now(timezone.utc).isoformat(),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'request':'Public script GET only, no collection'}
    (REPORT/'tag-provenance.json').write_text(json.dumps(result,indent=2))
    print('TAG_PROVENANCE',json.dumps(result))

def payloads(requests):
    out=[]
    for req in requests:
        url=req['url'];u=urlsplit(url)
        if 'collect' not in u.path:continue
        base=parse_qs(u.query,keep_blank_values=True)
        lines=(req.get('body') or '').splitlines() or ['']
        for line in lines:
            d={k:v[-1] for k,v in base.items()};d.update({k:v[-1] for k,v in parse_qs(line,keep_blank_values=True).items()})
            out.append(d)
    return out

def context(browser,folder,state='unset',real=False):
    ctx=browser.new_context(viewport={'width':375,'height':900},service_workers='block',accept_downloads=False)
    recorded=[];loads=[]
    tag=Path('public-google-tag.js').read_bytes() if real else b'window.__ipd_inert_tag=true;'
    root=(ROOT/folder).resolve()
    def guard(route):
        req=route.request;u=urlsplit(req.url)
        if req.url==TAG and req.method=='GET':
            loads.append('tag');route.fulfill(status=200,content_type='application/javascript',body=tag);return
        if u.scheme=='https' and u.hostname=='ibizaprivatedrivers.com' and req.method in ('GET','HEAD'):
            p=unquote(u.path).lstrip('/')
            if not p or p.endswith('/'):p+='index.html'
            f=(root/p).resolve()
            if f.is_relative_to(root) and f.is_file():
                route.fulfill(status=200,content_type=mimetypes.guess_type(str(f))[0] or 'application/octet-stream',body=f.read_bytes());return
            route.fulfill(status=404,content_type='text/plain',body='Missing isolated test resource');return
        recorded.append({'url':req.url,'method':req.method,'body':req.post_data or ''})
        route.abort()
    ctx.route('**/*',guard)
    ctx.route_web_socket('**/*',lambda ws:ws.close())
    if state!='unset':ctx.add_init_script("localStorage.setItem("+json.dumps(KEY)+","+json.dumps(state)+");")
    return ctx,recorded,loads

def page_ready(page,path,query=''):
    r=page.goto(ORIGIN+path+query,wait_until='load')
    assert r and r.status==200,path
    page.wait_for_function("typeof window.gtag==='function' && document.readyState==='complete'")

def browser_checks():
    from playwright.sync_api import sync_playwright
    result={'functional':{},'realTag':[],'warnings':[],'externalBrowserRequestsForwarded':0,'releaseReady':False}
    with sync_playwright() as pw:
        for engine in ['chromium','firefox','webkit']:
            browser=getattr(pw,engine).launch()
            try:
                ctx,recorded,loads=context(browser,'built-combined','denied')
                page=ctx.new_page();cases=0
                page_ready(page,'/multi-day-chauffeur-ibiza/')
                for width in [320,375,430]:
                    page.set_viewport_size({'width':width,'height':900})
                    for days in ['7','10','14','15','21','30']:
                        for coverage in ['Selected daily hours','Full-day chauffeur','24/7 coordinated driver shifts']:
                            page.locator('input[name="ipd-stay-duration"][value="'+days+'"]').check()
                            page.locator('#ipd-stay-coverage').select_option(label=coverage)
                            page.locator('#ipd-stay-prepare').click()
                            message=page.locator('#ipd-stay-message').input_value()
                            assert 'Duration: '+days+' days' in message and 'Coverage requested: '+coverage in message
                            assert page.locator('#ipd-stay-result').is_visible()
                            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                            page.locator('#ipd-stay-date').fill('2027-07-14')
                            page.locator('#ipd-stay-date').fill('')
                            assert page.locator('#ipd-stay-result').is_hidden()
                            cases+=1
                assert not loads and not payloads(recorded)
                ctx.close()
                for channel in ['whatsapp','email']:
                    ctx,recorded,loads=context(browser,'built-combined','denied');p=ctx.new_page()
                    page_ready(p,'/multi-day-chauffeur-ibiza/')
                    p.locator('input[value="14"]').check();p.locator('#ipd-stay-coverage').select_option(label='Full-day chauffeur')
                    p.locator('#ipd-stay-prepare').click();draft=p.locator('#ipd-stay-message').input_value()
                    if channel=='email':
                        p.locator('#ipd-stay-email').click(no_wait_after=True)
                        p.wait_for_timeout(200)
                        assert p.locator('#ipd-stay-email').count()==1
                    else:
                        p.locator('#ipd-stay-whatsapp').click(no_wait_after=True);p.wait_for_timeout(200)
                        nav=[r for r in recorded if urlsplit(r['url']).hostname=='wa.me']
                        assert nav and parse_qs(urlsplit(nav[-1]['url']).query)['text'][0]==draft
                    ctx.close()
                result['functional'][engine]={'durationCoverageViewportCases':cases,'whatsappDraftRoundTrip':True,'emailButtonPresent':True,'emailNativeApp':'not opened or certified'}
                print('PASS COMBINED BROWSER',engine,cases,'duration/coverage/viewport cases; denied consent; stale drafts; blocked WhatsApp handoff')
            finally:browser.close()
        browser=pw.chromium.launch()
        try:
            for folder,path,state,action in [
                ('built-baseline','/','unset','none'),
                ('built-privacy','/','unset','none'),
                ('built-combined','/','unset','reject'),
                ('built-privacy','/','unset','accept'),
                ('built-combined','/multi-day-chauffeur-ibiza/','granted','contact'),
                ('built-combined','/airport-transfers/','granted','contact'),
                ('built-combined','/fr/transfert-jet-prive-ibiza/','granted','contact'),
            ]:
                ctx,recorded,loads=context(browser,folder,state,True);p=ctx.new_page()
                errors=[];p.on('pageerror',lambda e:errors.append(str(e)[:160]))
                page_ready(p,path,QUERY);p.wait_for_timeout(1500)
                before=list(payloads(recorded));beforeloads=len(loads)
                if action in ('accept','reject'):
                    p.locator('#ipd-consent button[data-consent="'+('granted' if action=='accept' else 'denied')+'"]').click()
                    p.wait_for_timeout(1700)
                if action=='contact':
                    p.evaluate("""(mark)=>{let a=document.createElement('a');a.href='https://wa.me/34613756211?text='+mark;a.textContent='Synthetic test';document.body.appendChild(a);a.addEventListener('click',e=>e.preventDefault());a.click();a.remove();}""",MARK)
                    p.wait_for_timeout(1300)
                data=payloads(recorded)
                summary={'candidate':folder,'path':path,'state':state,'action':action,'tagLoadsBeforeAction':beforeloads,'tagLoads':len(loads),'eventsBeforeAction':dict(collections.Counter(d.get('en','unknown') for d in before)),'eventsAttempted':dict(collections.Counter(d.get('en','unknown') for d in data)),'syntheticPrivateMarkerInPayload':any(MARK in json.dumps(d) for d in data),'locations':sorted(set(d.get('dl','') for d in data)),'campaignSource':sorted(set(d.get('cs','') for d in data)),'campaignMedium':sorted(set(d.get('cm','') for d in data)),'googleRuntimeLoaded':p.evaluate("!!(window.google_tag_manager && window.google_tag_manager['G-BB9SWKE384'])"),'errors':errors}
                result['realTag'].append(summary);print('REAL_TAG_CASE',json.dumps(summary))
                if folder!='built-baseline' and state=='unset':assert beforeloads==0 and not before
                if action=='reject':assert not loads and not data
                if action in ('accept','contact') and not data:result['warnings'].append('No real payload observed for '+path)
                if folder!='built-baseline' and summary['syntheticPrivateMarkerInPayload']:result['warnings'].append('Sensitive synthetic marker would be sent from '+folder+path)
                ctx.close()
            ctx,recorded,loads=context(browser,'built-combined','unset',True);p=ctx.new_page()
            page_ready(p,'/');p.locator('#ipd-consent button[data-consent="granted"]').click();p.wait_for_timeout(1600)
            assert loads
            p2=ctx.new_page();page_ready(p2,'/multi-day-chauffeur-ibiza/');p2.wait_for_timeout(1200)
            start=len(recorded)
            p2.evaluate("localStorage.removeItem('ipd_google_consent_v1')")
            p.wait_for_timeout(500)
            granted_in_other=p.evaluate("window.dataLayer.map(x=>Array.from(x)).filter(x=>x[0]==='consent'&&x[1]==='update').slice(-1)[0]?.[2]?.analytics_storage")
            p.evaluate("window.gtag('event','ipd_synthetic_after_cross_tab_withdrawal',{page_location:'https://ibizaprivatedrivers.com/'})")
            p.wait_for_timeout(1500)
            cross=payloads(recorded[start:])
            result['crossTabWithdrawal']={'consentInOtherTab':granted_in_other,'attemptedEvents':dict(collections.Counter(d.get('en','unknown') for d in cross))}
            print('CROSS_TAB_WITHDRAWAL',json.dumps(result['crossTabWithdrawal']))
            if granted_in_other!='denied':result['warnings'].append('Consent state not synchronized after another tab removes consent')
            ctx.close()
            ctx,recorded,loads=context(browser,'built-combined','unset',True);p=ctx.new_page()
            page_ready(p,'/');p.locator('#ipd-consent button[data-consent="granted"]').click();p.wait_for_timeout(1600)
            before_reset_cookies=[c['name'] for c in ctx.cookies() if c['name'].startswith('_ga')]
            start=len(recorded);load_start=len(loads)
            p.evaluate("""()=>{let a=document.createElement('a');a.href='#';a.setAttribute('data-reset-consent','');document.body.appendChild(a);a.click();}""")
            p.wait_for_timeout(1700)
            after=payloads(recorded[start:])
            result['sameTabWithdrawal']={'consentStored':p.evaluate("localStorage.getItem('ipd_google_consent_v1')"),'newTagLoads':len(loads)-load_start,'attemptedEvents':dict(collections.Counter(d.get('en','unknown') for d in after)),'analyticsCookieNamesBefore':before_reset_cookies,'analyticsCookieNamesAfter':[c['name'] for c in ctx.cookies() if c['name'].startswith('_ga')]}
            print('SAME_TAB_WITHDRAWAL',json.dumps(result['sameTabWithdrawal']));ctx.close()
        finally:browser.close()
    (REPORT/'diagnostic.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print('DIAGNOSTIC_COMPLETE',json.dumps({'functional':result['functional'],'warnings':result['warnings'],'releaseReady':False,'externalBrowserRequestsForwarded':0}))

if __name__=='__main__':
    mode=sys.argv[1]
    {'prepare':materialize,'static':static,'download-tag':download_tag,'browser':browser_checks}[mode]()
