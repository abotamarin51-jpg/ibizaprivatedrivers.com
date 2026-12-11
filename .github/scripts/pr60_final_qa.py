import contextlib, functools, hashlib, http.server, json, re, subprocess, sys, threading
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit
BASE="cbb55583da20051ade3a517ad694ec9ad7a1c3aa"
CAND="9f8d4445760c909694bdb0d8591257ea37c41bb0"
BLOB="2c681dfba46c2bec8ac7dd3cdbd1bae89e1dd579"
ORIGIN="https://ibizaprivatedrivers.com"
def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
def hashes(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}
def source():
    a,b=Path("baseline"),Path("candidate")
    assert git(a,"rev-parse","HEAD")==BASE and git(b,"rev-parse","HEAD")==CAND
    assert git(b,"rev-parse","HEAD:analytics.js")==BLOB
    def entries(root):
        return {line.split("\t",1)[1]:line.split("\t",1)[0] for line in git(root,"ls-tree","-r","HEAD").splitlines()}
    x,y=entries(a),entries(b)
    assert len(x)==len(y)==140 and set(x)==set(y)
    assert {p for p in x if x[p]!=y[p]}=={"analytics.js"}
    for f in ("sitemap.xml","sitemap-priority.xml"):
        assert (a/f).read_bytes()==(b/f).read_bytes()
    print("PASS exact PR60 blob on published PR63; 139/140 source files unchanged, sitemaps byte-identical")
def urls(root,file):
    return [n.text for n in ET.parse(root/file).getroot().findall("{*}url/{*}loc")]
def file_for(root,u):
    p=urlsplit(u).path.lstrip("/")
    return root/(p+"index.html" if not p or p.endswith("/") else p)
def build():
    a,b=Path("built-baseline"),Path("built-candidate")
    x,y=hashes(a),hashes(b)
    assert set(x)==set(y) and len(x)==131
    spanish="conductor-privado-ibiza/index.html"
    old,new=(a/spanish).read_text(),(b/spanish).read_text()
    oldrev="/assets/css/style.css?v="+BASE
    newrev="/assets/css/style.css?v="+CAND
    assert old.count(oldrev)==1 and new.count(newrev)==1 and old.replace(oldrev,newrev)==new
    assert x["assets/css/style.css"]==y["assets/css/style.css"]
    y[spanish]=x[spanish]
    assert {p for p in x if x[p]!=y[p]}=={"analytics.js"}
    for f,n in (("sitemap.xml",99),("sitemap-priority.xml",33)):
        assert (a/f).read_bytes()==(b/f).read_bytes()
        u=urls(b,f)
        assert len(u)==len(set(u))==n
        assert all(file_for(b,v).is_file() for v in u)
    print("PASS two Pages builds: 131/131 files, only analytics.js changed plus exact generated Spanish cache revision; 99/33 routes preserved")
class LocalHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self): self.send_error(405)
@contextlib.contextmanager
def serve(root):
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(LocalHandler,directory=str(root.resolve())))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try: yield f"http://127.0.0.1:{server.server_port}"
    finally: server.shutdown();server.server_close();thread.join()
EXPECTED={
"/travel-advisors-concierge-ibiza/":"b2b_partner",
"/international-private-clients-ibiza/":"international_client",
"/blog/private-driver-ibiza-usa-uk-travel-guide-2026/":"international_guide",
"/fr/guides/chauffeur-prive-ibiza-france-suisse-monaco-2026/":"international_guide",
"/de/guides/privatchauffeur-ibiza-deutschland-schweiz-2026/":"international_guide",
"/ar/guides/chauffeur-ibiza-uae-saudi-qatar-kuwait-2026/":"international_guide",
"/fr/transfert-jet-prive-ibiza/":"private_aviation",
"/de/privatjet-transfer-ibiza/":"private_aviation",
"/ar/private-jet-transfer-ibiza/":"private_aviation",
"/multi-day-chauffeur-ibiza/":"multi_day_chauffeur",
"/conductor-privado-ibiza/":"private_driver",
"/":"general_private_transport",
}
CLICK=r"""() => {
  const links=[['https://wa.me/34613756211?text=SYNTHETIC_PRIVATE_TEXT','whatsapp_click'],
    ['mailto:info@example.invalid?body=SYNTHETIC_PRIVATE_TEXT','email_click'],['tel:+0000000000','phone_click'],
    ['https://example.invalid/','']];
  for(const [href,name] of links){
    const a=document.createElement('a');a.href=href;a.textContent='Synthetic test';document.body.appendChild(a);
    a.addEventListener('click',e=>e.preventDefault());
    a.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}));a.remove();
  }
  return (window.dataLayer||[]).map(x=>Array.from(x)).filter(x=>x[0]==='event'&&['whatsapp_click','email_click','phone_click'].includes(x[1]));
}"""
def browser():
    from playwright.sync_api import sync_playwright
    cases=0
    preexisting_query=False
    errors=[]
    with serve(Path("built-baseline")) as a,serve(Path("built-candidate")) as b,sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            def session(origin,path,width,state):
                ctx=browser.new_context(viewport={"width":width,"height":900},service_workers="block",accept_downloads=False)
                target=urlsplit(origin)
                def guard(route):
                    u=urlsplit(route.request.url)
                    if route.request.method in ("GET","HEAD") and (u.scheme,u.hostname,u.port)==(target.scheme,target.hostname,target.port):
                        route.continue_()
                    else: route.abort()
                ctx.route("**/*",guard)
                ctx.add_init_script("(()=>{try{localStorage.removeItem('ipd_google_consent_v1');"+("localStorage.setItem('ipd_google_consent_v1',"+json.dumps(state)+");" if state else "")+"}catch(e){};navigator.sendBeacon=()=>false;window.open=()=>null;HTMLFormElement.prototype.submit=()=>{};})()")
                page=ctx.new_page()
                page_errors=[]
                page.on("pageerror",lambda e:page_errors.append(str(e)))
                res=page.goto(origin+path+"?probe=SYNTHETIC_PAGE_QUERY#SYNTHETIC_FRAGMENT",wait_until="load",timeout=20000)
                assert res and res.status==200, path
                page.wait_for_function("typeof window.gtag === 'function' && document.readyState === 'complete'")
                return ctx,page,page_errors
            for path,intent in EXPECTED.items():
                for width,state in ((375,"granted"),(320,"denied"),(430,None)):
                    ctx,page,errs=session(b,path,width,state)
                    try:
                        assert page.locator("body").is_visible()
                        result=page.evaluate(CLICK)
                        assert len(result)==(3 if state=="granted" else 0),(path,state,result)
                        for event in result:
                            p=event[2]
                            assert p["service_intent"]==intent,(path,p["service_intent"],intent)
                            lang=page.locator("html").get_attribute("lang").lower().split("-")[0]
                            assert p["page_language"]==(lang if lang in ("en","es","fr","de","ar") else "other")
                            assert p["page_location"]==b+path and p["page_path"]==path
                            assert "link_url" not in p and "SYNTHETIC_" not in json.dumps(p)
                        if state is None:
                            accept=page.locator('#ipd-consent button[data-consent="granted"]')
                            assert accept.count()==1
                            accept.click()
                            assert page.evaluate("localStorage.getItem('ipd_google_consent_v1')")=="granted"
                            pv=page.evaluate("(window.dataLayer||[]).map(x=>Array.from(x)).filter(x=>x[0]==='event'&&x[1]==='page_view')")
                            if any("SYNTHETIC_PAGE_QUERY" in json.dumps(e) for e in pv):preexisting_query=True
                            assert len(page.evaluate(CLICK))==3
                        if errs: errors.append((path,state,errs))
                        cases+=1
                    finally:ctx.close()
            # Verify unchanged visible rendering, link destinations and consent banner on representative full pages.
            for path in ("/","/multi-day-chauffeur-ibiza/","/fr/transfert-jet-prive-ibiza/","/de/privatjet-transfer-ibiza/","/ar/private-jet-transfer-ibiza/","/travel-advisors-concierge-ibiza/"):
                for width in (320,1280):
                    values=[]
                    for origin in (a,b):
                        ctx,page,errs=session(origin,path,width,"denied")
                        try:
                            value=page.evaluate("""() => ({title:document.title,text:document.body.innerText,links:Array.from(document.querySelectorAll('a[href]')).map(e=>[e.getAttribute('href'),e.textContent.trim()]),width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight})""")
                            values.append(value)
                        finally:ctx.close()
                    assert values[0]==values[1],(path,width,"render or contact regression")
            # Confirm the existing page-view query risk is not introduced by the candidate.
            ctx,page,errs=session(a,"/multi-day-chauffeur-ibiza/",375,None)
            try:
                page.locator('#ipd-consent button[data-consent="granted"]').click()
                pv=page.evaluate("(window.dataLayer||[]).map(x=>Array.from(x)).filter(x=>x[0]==='event'&&x[1]==='page_view')")
                baseline_query=any("SYNTHETIC_PAGE_QUERY" in json.dumps(e) for e in pv)
                assert baseline_query==preexisting_query
            finally:ctx.close()
        finally:browser.close()
    print("PASS browser: "+str(cases)+" full-page consent/contact cases; 12 baseline/candidate visual/link comparisons")
    print("Existing page JS errors (external scripts blocked):",json.dumps(errors))
    print("RELEASE GATE: existing explicit page_view includes query/fragment in both baseline and candidate:",preexisting_query)
    print("GA4 Enhanced Measurement / actual network payload and data redaction settings not tested; no external requests allowed.")
if __name__=="__main__":
    {"source":source,"build":build,"browser":browser}[sys.argv[1]]()
