"""QA only: precise cookie cleanup and per-event leak isolation. Never forward requests."""
import collections, hashlib, json, subprocess, sys
from pathlib import Path
import ipd_deep_qa_20261212 as qa
OLD='bf1751fce61e2cc9e4122a02594573ecaa99acbc285493650dfb3765967edbbc'
NEW='9da7c2c3a2e53253efa1f4528001175b9e19f5d251e3eac767691f925e799e46'
HERE=Path(__file__).parent

def patch():
    fragment=(HERE/'ipd_cookie_cleanup_fragment.js').read_text()
    for folder in ['privacy','combined']:
        f=Path(folder)/'assets/ipd-analytics-bootstrap.js';old=f.read_text()
        assert hashlib.sha256(old.encode()).hexdigest()==OLD
        new=old.replace('  function setConsent(choice) {',fragment+'  function setConsent(choice) {')
        new=new.replace("    window['ga-disable-' + id] = !granted;","    window['ga-disable-' + id] = !granted;\n    if (!granted) eraseAnalyticsCookies();")
        new=new.replace("  if (readConsent() === 'granted') setConsent('granted');","  if (readConsent() === 'granted') setConsent('granted');\n  else eraseAnalyticsCookies();")
        assert hashlib.sha256(new.encode()).hexdigest()==NEW
        f.write_text(new)
    subprocess.run(['node','--check','combined/assets/ipd-analytics-bootstrap.js'],check=True)
    print('COOKIE_CANDIDATE_SHA256',NEW)

def profile(requests):
    rows=qa.payloads(requests);events={}
    for d in rows:
        name=d.get('en','unknown')
        item=events.setdefault(name,{'attempts':0,'sensitiveFields':set(),'sequences':set()})
        item['attempts']+=1
        item['sensitiveFields'].update(k for k,v in d.items() if qa.MARK in v)
        item['sequences'].add((d.get('_s',''),d.get('dl','')))
    return {name:{'transportAttempts':d['attempts'],'logicalSequencesObserved':len(d['sequences']),'sensitiveFields':sorted(d['sensitiveFields'])} for name,d in events.items()}

def fixture_matrix(pw):
    code=Path('combined/assets/ipd-analytics-bootstrap.js').read_text()
    results=[];browser=pw.chromium.launch()
    try:
        for host in ['ibizaprivatedrivers.com','www.ibizaprivatedrivers.com']:
            for path in ['/','/multi-day-chauffeur-ibiza/']:
                for choice in ['unset','denied','withdraw']:
                    ctx=browser.new_context(service_workers='block');html='<html><head><title>Isolated fixture</title><link rel="canonical" href="'+qa.ORIGIN+path+'"></head><body><textarea id="draft">Synthetic draft kept</textarea></body></html>'
                    def guard(route):
                        u=qa.urlsplit(route.request.url)
                        if u.hostname==host:route.fulfill(status=200,content_type='text/html',body=html)
                        elif route.request.url==qa.TAG:route.fulfill(status=200,content_type='application/javascript',body='window.__fixtureTag=true;')
                        else:route.abort()
                    ctx.route('**/*',guard);ctx.route_web_socket('**/*',lambda ws:ws.close())
                    cookies=[]
                    for domain in ['.ibizaprivatedrivers.com',host]:
                        for cookie_path in set(['/',path]):
                            for name in ['_ga','_ga_BB9SWKE384','_ga_OTHER','ipd_essential']:
                                cookies.append({'name':name,'value':'synthetic','domain':domain,'path':cookie_path,'secure':True})
                    ctx.add_cookies(cookies);p=ctx.new_page()
                    try:
                        p.goto('https://'+host+path)
                        p.evaluate('(x)=>{localStorage.setItem("ipd_test_draft","Synthetic draft kept");if(x!=="unset")localStorage.setItem("'+qa.KEY+'",x==="withdraw"?"granted":"denied");}',choice)
                        p.add_script_tag(content=code)
                        if choice=='withdraw':p.evaluate('localStorage.setItem("'+qa.KEY+'","denied");window.ipdAnalytics.setConsent("denied");')
                        names={c['name'] for c in ctx.cookies(['https://'+host+path])}
                        assert not(names&{'_ga','_ga_BB9SWKE384'}),(host,path,choice,names)
                        assert {'_ga_OTHER','ipd_essential'}<=names
                        assert p.locator('#draft').input_value()=='Synthetic draft kept'
                        assert p.evaluate('localStorage.getItem("ipd_test_draft")')=='Synthetic draft kept'
                        assert p.evaluate('window["ga-disable-G-BB9SWKE384"]') is True
                        results.append({'host':host,'path':path,'scenario':choice,'passed':True})
                    finally:ctx.close()
    finally:browser.close()
    print('PASS_COOKIE_FIXTURE_MATRIX',json.dumps({'cases':len(results),'realGoogleLibrary':False,'externalRequestsForwarded':0}))
    return results

def verify():
    from playwright.sync_api import sync_playwright
    result={'releaseReady':False,'externalBrowserRequestsForwarded':0,'cookieCandidateSHA256':NEW}
    with sync_playwright() as pw:
        result['fixtureMatrix']=fixture_matrix(pw)
        browser=pw.chromium.launch()
        try:
            ctx,recorded,loads=qa.context(browser,'built-combined','unset',True);p=ctx.new_page()
            try:
                qa.page_ready(p,'/multi-day-chauffeur-ibiza/',qa.QUERY)
                p.wait_for_timeout(500);assert len(loads)==0 and not qa.payloads(recorded)
                p.locator('#ipd-consent button[data-consent="granted"]').click();p.wait_for_timeout(2400)
                p.evaluate("""mark=>{let a=document.createElement('a');a.id='ipd-qa-precise-contact';a.href='https://wa.me/34613756211?text='+mark;a.target='_blank';a.rel='noopener noreferrer';a.textContent='Synthetic test contact';document.body.appendChild(a);}""",qa.MARK)
                p.locator('#ipd-qa-precise-contact').click();p.wait_for_timeout(6500)
                p.evaluate("window.dispatchEvent(new Event('pagehide'))");p.wait_for_timeout(1000)
                events=profile(recorded)
                assert events.get('whatsapp_click'), 'Manual contact must remain measurable'
                assert not events['whatsapp_click']['sensitiveFields'], 'Manual contact privacy regression'
                assert events.get('click'), 'Automatic outbound needs direct observation'
                result['perEventPrivacy']=events
                result['automaticOutboundStillSensitive']=bool(events['click']['sensitiveFields'])
                result['dataLayerManualContactEvents']=p.evaluate("window.dataLayer.map(x=>Array.from(x)).filter(x=>x[0]==='event'&&x[1]==='whatsapp_click').length")
                assert result['dataLayerManualContactEvents']==1
                print('PER_EVENT_PRIVACY_DIAGNOSTIC',json.dumps({'events':events,'automaticOutboundStillSensitive':result['automaticOutboundStillSensitive'],'dataLayerManualContactEvents':1,'releaseReady':False}))
            finally:ctx.close()
            result['realCookieWithdrawal']=[]
            for scenario in ['same_tab_controller','cross_tab']:
                ctx,recorded,loads=qa.context(browser,'built-combined','unset',True);p=ctx.new_page()
                try:
                    qa.page_ready(p,'/multi-day-chauffeur-ibiza/')
                    p.locator('#ipd-consent button[data-consent="granted"]').click();p.wait_for_timeout(2200)
                    p.locator('input[name="ipd-stay-duration"][value="14"]').check()
                    p.locator('#ipd-stay-coverage').select_option(label='Full-day chauffeur')
                    p.locator('#ipd-stay-prepare').click();draft=p.locator('#ipd-stay-message').input_value()
                    p.evaluate("document.cookie='ipd_essential=keep; Path=/; Secure';localStorage.setItem('ipd_test_draft','keep');")
                    before={c['name'] for c in ctx.cookies()}
                    assert {'_ga','_ga_BB9SWKE384'}<=before, 'Must observe real GA cookies before cleanup'
                    withdrawing=p
                    if scenario=='cross_tab':
                        withdrawing=ctx.new_page();qa.page_ready(withdrawing,'/')
                    p.wait_for_timeout(6800);start=len(recorded)
                    withdrawing.evaluate("localStorage.setItem('ipd_google_consent_v1','denied');window.ipdAnalytics.setConsent('denied');")
                    p.wait_for_function("window['ga-disable-G-BB9SWKE384']===true")
                    p.evaluate("gtag('event','ipd_synthetic_after_cookie_withdrawal',{page_location:'https://ibizaprivatedrivers.com/'});window.dispatchEvent(new Event('pagehide'));")
                    p.wait_for_timeout(2200)
                    after={c['name'] for c in ctx.cookies()}
                    assert not(after&{'_ga','_ga_BB9SWKE384'}),after
                    assert 'ipd_essential' in after
                    assert p.locator('#ipd-stay-message').input_value()==draft
                    assert p.evaluate("localStorage.getItem('ipd_test_draft')")=='keep'
                    events=profile(recorded[start:]);assert not events.get('ipd_synthetic_after_cookie_withdrawal')
                    item={'scenario':scenario,'removedCookieNames':sorted(before-after),'eventsAfterWithdrawal':events,'enquiryDraftPreserved':True,'unrelatedStoragePreserved':True,'newSyntheticEventBlocked':True}
                    result['realCookieWithdrawal'].append(item);print('PASS_REAL_COOKIE_WITHDRAWAL',json.dumps(item))
                    if scenario=='same_tab_controller':
                        tag_count=len(loads)
                        p.evaluate("localStorage.setItem('ipd_google_consent_v1','granted');window.ipdAnalytics.setConsent('granted');window.ipdAnalytics.setConsent('granted');")
                        p.wait_for_timeout(1200)
                        assert len(loads)==tag_count
                        assert p.evaluate("window['ga-disable-G-BB9SWKE384']") is False
                        assert p.evaluate("window.dataLayer.map(x=>Array.from(x)).filter(x=>x[0]==='event'&&x[1]==='page_view').length")==1
                        result['repeatGrantNoExtraTagOrManualPageview']=True
                finally:ctx.close()
        finally:browser.close()
    Path('qa-results/cookie-event-gate.json').write_text(json.dumps(result,indent=2))
    print('COOKIE_EVENT_GATE_COMPLETE',json.dumps({'fixtureCases':len(result['fixtureMatrix']),'realWithdrawalCases':len(result['realCookieWithdrawal']),'automaticOutboundStillSensitive':result['automaticOutboundStillSensitive'],'releaseReady':False,'externalBrowserRequestsForwarded':0}))

if __name__=='__main__': {'patch':patch,'verify':verify}[sys.argv[1]]()
