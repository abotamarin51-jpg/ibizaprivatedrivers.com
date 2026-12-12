"""QA-only follow-up: patch temporary candidates and observe intercepted real-library payloads.
All browser requests use the egress-blocked route handler from the diagnostic harness.
"""
import collections, hashlib, json, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit
import ipd_deep_qa_20261212 as qa

def patch():
    original=Path('control/.github/preparation/ipd-20261212/bootstrap.js').read_text()
    proposed=original.replace('  var granted = false;',"  var granted = false;\n  // Stop collection immediately on withdrawal, including already loaded Google tags.\n  window['ga-disable-' + id] = true;")
    proposed=proposed.replace("    granted = choice === 'granted';","    granted = choice === 'granted';\n    window['ga-disable-' + id] = !granted;")
    needle='  window.ipdAnalytics = {setConsent: setConsent, context: context};'
    insert="""  // Withdrawal in another tab must not leave this document measuring under old consent.
  // Do not reload the other tab: preserve any enquiry draft the visitor is preparing.
  function syncWithdrawal() {
    if (readConsent() !== 'granted') setConsent('denied');
  }
  window.addEventListener('storage', function (event) {
    if (event.key === key || event.key === null) syncWithdrawal();
  });
  window.addEventListener('pageshow', syncWithdrawal);
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible') syncWithdrawal();
  });
"""+needle
    assert proposed.count(needle)==1
    proposed=proposed.replace(needle,insert).encode()
    assert hashlib.sha256(proposed).hexdigest()=='bf1751fce61e2cc9e4122a02594573ecaa99acbc285493650dfb3765967edbbc'
    for folder in ['privacy','combined']:
        f=Path(folder)/'assets/ipd-analytics-bootstrap.js'
        assert f.read_bytes()==original.encode(), 'Unexpected temporary bootstrap'
        f.write_bytes(proposed)
    code=r"""const fs=require('fs'),vm=require('vm'),assert=require('assert').strict;
const code=fs.readFileSync('combined/assets/ipd-analytics-bootstrap.js','utf8');
let stored=null, tags=[], events={}, docEvents={};
const document={readyState:'complete',title:'Static test',referrer:'https://chatgpt.com/c/PRIVATE?text=PRIVATE',visibilityState:'visible',querySelector(){return {href:'https://ibizaprivatedrivers.com/multi-day-chauffeur-ibiza/?PRIVATE#PRIVATE'}},head:{appendChild(s){tags.push(s)}},createElement(){return {}},addEventListener(n,f){docEvents[n]=f}};
const window={localStorage:{getItem(){return stored}},addEventListener(n,f){events[n]=f}};
const ctx={window,document,URL,Date};vm.createContext(ctx);vm.runInContext(code,ctx);
let count=0;function check(ok,msg){assert(ok,msg);count++;}
const last=()=>window.dataLayer.filter(x=>x[0]==='consent'&&x[1]==='update').at(-1)?.[2].analytics_storage;
check(window['ga-disable-G-BB9SWKE384']===true,'default opt out');check(tags.length===0,'no library before opt in');
stored='granted';window.ipdAnalytics.setConsent('granted');
check(window['ga-disable-G-BB9SWKE384']===false,'grant releases opt out');check(tags.length===1,'one library');check(last()==='granted','grant signal');
window.ipdAnalytics.setConsent('granted');check(tags.length===1,'repeat grant no extra library');
check(window.dataLayer.filter(x=>x[0]==='event'&&x[1]==='page_view').length===1,'one pageview');
stored=null;events.storage({key:'ipd_google_consent_v1'});
check(window['ga-disable-G-BB9SWKE384']===true,'other tab withdrawal blocks');check(last()==='denied','other tab signal denied');check(tags.length===1,'no reload or duplicate tag');
stored='granted';window.ipdAnalytics.setConsent('granted');stored=null;events.pageshow();check(last()==='denied','bfcache resume checks storage');
stored='granted';window.ipdAnalytics.setConsent('granted');stored='denied';docEvents.visibilitychange();check(last()==='denied','visible tab checks stored denial');
stored='granted';window.ipdAnalytics.setConsent('granted');stored=null;events.storage({key:null});check(last()==='denied','storage clear');
window.ipdAnalytics.setConsent('denied');check(window['ga-disable-G-BB9SWKE384']===true,'same tab explicit denial');
check(!JSON.stringify(window.dataLayer).includes('PRIVATE'),'no private URL/referrer strings');
console.log('PASS '+count+' withdrawal unit assertions; no network');"""
    Path('qa-results/withdrawal-unit.js').write_text(code)
    subprocess.run(['node','qa-results/withdrawal-unit.js'],check=True)
    print('PASS TEMPORARY WITHDRAWAL PATCH:',hashlib.sha256(proposed).hexdigest(),'; no protected ref changed')

def summary(requests):
    rows=qa.payloads(requests)
    groups=collections.Counter((d.get('en','unknown'),d.get('_s','missing'),d.get('dl','')) for d in rows)
    return {
        'attempts':dict(collections.Counter(d.get('en','unknown') for d in rows)),
        'logicalSequences':[{'event':en,'sequence':seq,'location':dl,'attempts':n} for (en,seq,dl),n in groups.items()],
        'syntheticPrivateMarker':any(qa.MARK in json.dumps(d) for d in rows),
        'sensitiveFields':sorted({k for d in rows for k,v in d.items() if qa.MARK in v}),
        'manualContactObserved':any(d.get('en')=='whatsapp_click' for d in rows),
        'automaticOutboundObserved':any(d.get('en')=='click' for d in rows),
        'collectionEndpoints':sorted({urlsplit(r['url']).netloc+urlsplit(r['url']).path for r in requests if 'collect' in urlsplit(r['url']).path}),
        'googleExtraScriptRequestsBlocked':sorted({urlsplit(r['url']).netloc+urlsplit(r['url']).path for r in requests if '.js' in urlsplit(r['url']).path or '/gtag/' in r['url']})
    }

def verify():
    from playwright.sync_api import sync_playwright
    result={'externalBrowserRequestsForwarded':0,'releaseReady':False,'contacts':[]}
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            for folder in ['built-baseline','built-combined']:
                ctx,recorded,loads=qa.context(browser,folder,'granted',True)
                p=ctx.new_page()
                try:
                    qa.page_ready(p,'/multi-day-chauffeur-ibiza/',qa.QUERY)
                    p.wait_for_timeout(2500)
                    p.evaluate("""mark=>{const a=document.createElement('a');a.id='ipd-qa-trusted-contact';a.href='https://wa.me/34613756211?text='+mark;a.target='_blank';a.rel='noopener noreferrer';a.textContent='Synthetic test contact';document.body.appendChild(a);}""",qa.MARK)
                    p.locator('#ipd-qa-trusted-contact').click()
                    p.wait_for_timeout(6500)
                    p.evaluate("window.dispatchEvent(new Event('pagehide'))")
                    p.wait_for_timeout(1000)
                    s=summary(recorded);s['candidate']=folder
                    s['dataLayerManualContactEvents']=p.evaluate("window.dataLayer.map(x=>Array.from(x)).filter(x=>x[0]==='event'&&x[1]==='whatsapp_click').length")
                    assert s['dataLayerManualContactEvents']==1
                    result['contacts'].append(s)
                    print('TRUSTED_CONTACT_DIAGNOSTIC',json.dumps(s))
                finally:ctx.close()
            ctx,recorded,loads=qa.context(browser,'built-combined','unset',True)
            p=ctx.new_page()
            try:
                qa.page_ready(p,'/multi-day-chauffeur-ibiza/')
                p.locator('#ipd-consent button[data-consent="granted"]').click()
                p.wait_for_timeout(1800)
                p.locator('input[name="ipd-stay-duration"][value="14"]').check()
                p.locator('#ipd-stay-coverage').select_option(label='Full-day chauffeur')
                p.locator('#ipd-stay-prepare').click()
                draft=p.locator('#ipd-stay-message').input_value()
                p2=ctx.new_page();qa.page_ready(p2,'/');p2.wait_for_timeout(1600)
                p2.evaluate("localStorage.removeItem('ipd_google_consent_v1')")
                p.wait_for_function("window['ga-disable-G-BB9SWKE384']===true")
                assert p.evaluate("window.dataLayer.map(x=>Array.from(x)).filter(x=>x[0]==='consent'&&x[1]==='update').slice(-1)[0][2].analytics_storage")=='denied'
                assert p.locator('#ipd-stay-message').input_value()==draft
                start=len(recorded)
                p.evaluate("gtag('event','ipd_synthetic_after_cross_tab_withdrawal',{page_location:'https://ibizaprivatedrivers.com/'})")
                p.evaluate("window.dispatchEvent(new Event('pagehide'))")
                p.wait_for_timeout(2500)
                s=summary(recorded[start:]);s['draftRetained']=True;s['gaDisable']=True;s['consent']='denied'
                assert not any(d.get('en')=='ipd_synthetic_after_cross_tab_withdrawal' for d in qa.payloads(recorded[start:]))
                result['crossTabWithdrawal']=s
                print('PASS CROSS_TAB_WITHDRAWAL_FIX',json.dumps(s))
            finally:ctx.close()
            ctx,recorded,loads=qa.context(browser,'built-combined','unset',True)
            p=ctx.new_page()
            try:
                qa.page_ready(p,'/');p.locator('#ipd-consent button[data-consent="granted"]').click();p.wait_for_timeout(2000)
                start=len(recorded);tags=len(loads)
                p.evaluate("""()=>{let a=document.createElement('a');a.href='#';a.setAttribute('data-reset-consent','');document.body.appendChild(a);a.click();}""")
                p.wait_for_timeout(2200)
                assert p.evaluate("window['ga-disable-G-BB9SWKE384']") is True
                assert p.evaluate("localStorage.getItem('ipd_google_consent_v1')") is None
                assert len(loads)==tags
                s=summary(recorded[start:]);s['gaDisable']=True;s['newTagLoads']=len(loads)-tags
                s['remainingAnalyticsCookieNames']=[c['name'] for c in ctx.cookies() if c['name'].startswith('_ga')]
                result['sameTabWithdrawal']=s
                print('PASS SAME_TAB_WITHDRAWAL_FIX',json.dumps(s))
            finally:ctx.close()
            ctx,recorded,loads=qa.context(browser,'built-combined','granted',True);p=ctx.new_page()
            try:
                p.goto(qa.ORIGIN+'/',referer='https://chatgpt.com/c/'+qa.MARK+'?message='+qa.MARK,wait_until='load')
                p.wait_for_timeout(2500)
                rows=qa.payloads(recorded)
                refs=sorted({d.get('dr','') for d in rows})
                result['referrer']={'observed':bool(rows),'values':refs,'syntheticMarker':any(qa.MARK in r for r in refs)}
                assert not result['referrer']['syntheticMarker']
                print('PASS REFERRER_TEST',json.dumps(result['referrer']))
            finally:ctx.close()
        finally:browser.close()
    Path('qa-results/followup-diagnostic.json').write_text(json.dumps(result,indent=2))
    print('FOLLOWUP_COMPLETE',json.dumps({'crossTabFixed':True,'sameTabFixed':True,'releaseReady':False,'externalBrowserRequestsForwarded':0}))

if __name__=='__main__': {'patch':patch,'verify':verify}[sys.argv[1]]()
