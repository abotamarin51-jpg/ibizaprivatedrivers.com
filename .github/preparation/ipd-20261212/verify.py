import contextlib, functools, html, http.server, json, re, sys, threading
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit
from html.parser import HTMLParser
from prepare import PATHS
ORIGIN='https://ibizaprivatedrivers.com'
class Meta(HTMLParser):
    def __init__(self,s):
        super().__init__(convert_charrefs=True);self.canonical=[];self.alt=[];self.blocks=[];self.buf=None;self.links=[];self.feed(s);self.close()
    def handle_starttag(self,t,attrs):
        a=dict(attrs)
        if t=='link' and a.get('rel')=='canonical':self.canonical.append(a.get('href'))
        if t=='link' and a.get('rel')=='alternate':self.alt.append((a.get('hreflang'),a.get('href')))
        if t=='a' and a.get('href'):self.links.append(a['href'])
        if t=='script' and a.get('type')=='application/ld+json':self.buf=[]
    def handle_data(self,s):
        if self.buf is not None:self.buf.append(s)
    def handle_endtag(self,t):
        if t=='script' and self.buf is not None:self.blocks.append(json.loads(''.join(self.buf)));self.buf=None

def urls(root,f):return [n.text for n in ET.parse(root/f).getroot().findall('{*}url/{*}loc')]
def route_file(root,u):
    p=urlsplit(u).path.lstrip('/');return root/(p+'index.html' if not p or p.endswith('/') else p)
def verify_build(mode,a,b):
    for f,n in [('sitemap.xml',99),('sitemap-priority.xml',33)]:
        assert (a/f).read_bytes()==(b/f).read_bytes();u=urls(b,f);assert len(u)==len(set(u))==n
    count=0
    for u in urls(b,'sitemap.xml'):
        x,y=route_file(a,u),route_file(b,u);assert x.is_file() and y.is_file(),u
        before,after=Meta(x.read_text()),Meta(y.read_text())
        assert before.canonical==after.canonical==[u],u
        assert before.alt==after.alt,u
        assert all(v in after.links for v in before.links if v.startswith(('tel:','mailto:','https://wa.me/'))),u
        if mode=='privacy':assert before.blocks==after.blocks,u
        count+=1
    assert (a/'llms.txt').read_bytes()==(b/'llms.txt').read_bytes()
    assert (a/'llms-full.txt').read_bytes()==(b/'llms-full.txt').read_bytes()
    print('PASS',mode,'build:',count,'routes, 33 priority URLs, canonical/hreflang/contact links preserved; JSON-LD parsed')
    if mode=='commercial':
        name='multi-day-chauffeur-ibiza/index.html'
        x,y=(a/name).read_text(),(b/name).read_text()
        for pattern in [r'<script id="ipd-stay-quote-script">[\s\S]*?</script>',r'<style id="ipd-stay-quote-style">[\s\S]*?</style>',r'<div id="ipd-stay-quote"[\s\S]*?<noscript>']:
            assert re.search(pattern,x).group()==re.search(pattern,y).group(),'Selector regression'
        assert '"dateModified":"2026-12-11"' in y
        print('PASS published selector markup, CSS, JS and PR63 multi-day modification date preserved')
class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_POST(self):self.send_error(405)
@contextlib.contextmanager
def serve(root):
    s=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(root.resolve())))
    t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
    try:yield f'http://127.0.0.1:{s.server_port}'
    finally:s.shutdown();s.server_close();t.join()
def browser(mode,a,b):
    from playwright.sync_api import sync_playwright
    routes=['/'+p.replace('index.html','') for p in PATHS if p.endswith('index.html')]+['/conductor-privado-ibiza/']
    count=0;existing=[]
    with serve(a) as old,serve(b) as new,sync_playwright() as pw:
        br=pw.chromium.launch()
        try:
            def load(origin,path,width,choice):
                ctx=br.new_context(viewport={'width':width,'height':900},service_workers='block',accept_downloads=False,reduced_motion='reduce')
                allowed=urlsplit(origin);google=[];errors=[]
                def route(r):
                    u=urlsplit(r.request.url)
                    if (u.scheme,u.hostname,u.port)==(allowed.scheme,allowed.hostname,allowed.port) and r.request.method=='GET':r.continue_()
                    elif mode=='privacy' and u.hostname=='www.googletagmanager.com':google.append(r.request.url);r.fulfill(status=200,content_type='application/javascript',body='/* inert local test stub */')
                    else:r.abort()
                ctx.route('**/*',route)
                script="try { localStorage.removeItem('ipd_google_consent_v1'); "
                if choice:script+="localStorage.setItem('ipd_google_consent_v1',"+json.dumps(choice)+");"
                script+="} catch(e) {} navigator.sendBeacon=()=>false; window.open=()=>null; HTMLFormElement.prototype.submit=()=>{};"
                ctx.add_init_script(script);p=ctx.new_page();p.on('pageerror',lambda e:errors.append(str(e)))
                r=p.goto(origin+path+'?probe=SYNTHETIC_PRIVATE#SYNTHETIC_FRAGMENT',referer='https://ref.example/SYNTHETIC_PRIVATE?email=PRIVATE',wait_until='load')
                assert r and r.status==200
                p.evaluate('document.fonts.ready');p.wait_for_timeout(100)
                return ctx,p,google,errors
            if mode=='commercial':
                for path in routes:
                    for width in [320,375,430,1280]:
                        measurements=[]
                        for origin in [old,new]:
                            ctx,p,g,e=load(origin,path,width,'denied')
                            try:
                                assert p.locator('h1').count()>=1
                                measurements.append((p.evaluate('document.documentElement.scrollWidth'),e))
                            finally:ctx.close()
                        assert measurements[1][0]<=max(width,measurements[0][0])+1,(path,width,measurements)
                        assert measurements[1][1]==measurements[0][1],(path,measurements)
                        if measurements[0][0]>width+1:existing.append((path,width,measurements))
                        count+=1
                ctx,p,g,e=load(new,'/multi-day-chauffeur-ibiza/',375,'denied')
                combinations=0
                try:
                    for days in ['7','10','14','15','21','30']:
                        for cov in ['Selected daily hours','Full-day chauffeur','24/7 coordinated driver shifts']:
                            p.locator('input[name="ipd-stay-duration"][value="'+days+'"]').check()
                            p.locator('#ipd-stay-coverage').select_option(label=cov)
                            p.locator('#ipd-stay-prepare').click()
                            text=p.locator('#ipd-stay-message').input_value()
                            assert 'Duration: '+days+' days' in text and 'Coverage requested: '+cov in text
                            combinations+=1
                finally:ctx.close()
                print('PASS commercial browser:',count,'page/viewport regressions;',combinations,'selector combinations; baseline overflow:',json.dumps(existing))
            else:
                for path in ['/','/multi-day-chauffeur-ibiza/','/fr/','/de/','/ar/','/conductor-privado-ibiza/']:
                    for state in [None,'denied','granted']:
                        ctx,p,g,e=load(new,path,375,state)
                        try:
                            events=lambda:p.evaluate('(window.dataLayer||[]).map(x=>Array.from(x))')
                            pv=lambda:[x for x in events() if x[0]=='event' and x[1]=='page_view']
                            assert len(pv())==(1 if state=='granted' else 0),(path,state,pv())
                            assert len(g)==(1 if state=='granted' else 0),(path,state,g)
                            if state is None:
                                p.locator('#ipd-consent button[data-consent="granted"]').click()
                                p.wait_for_timeout(100);assert len(pv())==1 and len(g)==1
                            if state in [None,'granted']:
                                p.evaluate("window.ipdAnalytics.setConsent('granted');window.ipdAnalytics.setConsent('granted')")
                                assert len(pv())==1 and len(g)==1
                                assert pv()[0][2]['page_location']==ORIGIN+path
                                assert pv()[0][2]['page_referrer']=='https://ref.example/'
                                assert 'SYNTHETIC' not in json.dumps(events(), default=str)
                            assert not e,(path,e);count+=1
                        finally:ctx.close()
                print('PASS privacy browser:',count,'consent cases; no Google script before consent; one manual pageview; URL/referrer cleaned in locally queued events')
                print('RELEASE GATE: inert Google stub; real GA4 payload/Enhanced Measurement/UTM and click-id attribution not certified. No production release authorized.')
        finally:br.close()
if __name__=='__main__':
    mode,stage,a,b=sys.argv[1:];a,b=Path(a),Path(b)
    (verify_build if stage=='build' else browser)(mode,a,b)
