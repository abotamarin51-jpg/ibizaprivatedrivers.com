"""Read-only isolated QA of PR67 exact head. No merge, deployment, notification or GA4 write.
All browser requests are served from checked-out files or aborted by the reused guard.
The public Google tag is downloaded by GET once, then served locally. No collection is sent.
"""
import hashlib, importlib.util, json, re, subprocess, sys
from pathlib import Path
HEAD='5860051ca679d44f6a86d21eef96e12f6c64ff6a'
TREE='07ffd6b21bea5993ae1a508d3e6796d00e750c9e'
BOOT='25e2ca1c076f251d5d87e2891abfc91a1e8009baea72e971bdf604e7bd33ee80'
spec=importlib.util.spec_from_file_location('post_settings',Path(__file__).with_name('ipd-post-ga4-settings.py'))
post=importlib.util.module_from_spec(spec);spec.loader.exec_module(post)
qa=post.qa

def refs():
    post.refs()
    p=post.api('pulls/67')
    assert p['head']['sha']==HEAD and p['draft'] and p['state']=='open' and not p['merged'], 'STOP PR67 changed'
    assert qa.git('-C','privacy','rev-parse','HEAD')==HEAD
    assert qa.git('-C','privacy','rev-parse','HEAD^{tree}')==TREE
    print('PASS_EXACT_HEAD',HEAD,TREE,flush=True)

def source():
    refs()
    a,b=Path('baseline'),Path('privacy')
    before,after=post.prep.hashes(a),post.prep.hashes(b)
    assert len(before)==140 and len(after)==141
    assert set(after)-set(before)=={'assets/ipd-analytics-bootstrap.js'} and not(set(before)-set(after))
    changed=sorted(p for p in after if before.get(p)!=after[p])
    assert len(changed)==111
    for p in changed:
        if p in ['analytics.js','assets/ipd-analytics-bootstrap.js']:continue
        assert p.endswith('.html') and qa.replace_head((a/p).read_text())==(b/p).read_text(), 'Unexpected page content difference: '+p
    assert hashlib.sha256((b/'assets/ipd-analytics-bootstrap.js').read_bytes()).hexdigest()==BOOT
    previous=subprocess.check_output(['git','-C','baseline','show','393926e67317d4252f8e9ddd56b426badfd2d3a5:analytics.js'])
    assert previous==(b/'analytics.js').read_bytes()
    assert subprocess.check_output(['git','-C','baseline','diff','--name-only','393926e67317d4252f8e9ddd56b426badfd2d3a5',HEAD],text=True).splitlines()==['assets/ipd-analytics-bootstrap.js']
    for p in ['sitemap.xml','sitemap-priority.xml','robots.txt','llms.txt','llms-full.txt','conductor-privado-ibiza.md']:
        assert (a/p).read_bytes()==(b/p).read_bytes()
    for p in ['analytics.js','assets/ipd-analytics-bootstrap.js']:
        subprocess.run(['node','--check',str(b/p)],check=True)
    Path('qa-results/exact-source-hashes.json').write_text(json.dumps(after,sort_keys=True))
    print('PASS_SOURCE_REVIEW 111 intended paths; 109 loader-only HTML/layout changes; all commercial content preserved',flush=True)

def regression():
    post.browser_tests()
    result=json.loads(Path('qa-results/post-ga4-result.json').read_text())
    a=result['attribution']['built-privacy']
    assert a['campaignSource']==['ipd_qa'] and a['campaignMedium']==['email'] and a['campaignName']==['ipd_2027']
    assert not any('Manual UTM' in p for p in result['pending'])
    print('PASS_CURRENT_HEAD_REAL_LIBRARY_REGRESSION',HEAD,flush=True)

def extra():
    from playwright.sync_api import sync_playwright
    rows=[]
    with sync_playwright() as pw:
        for engine in ['chromium','firefox','webkit']:
            browser=getattr(pw,engine).launch()
            try:
                for path in post.PATHS:
                    ctx,recorded,loads=qa.context(browser,'built-privacy','unset',True)
                    try:
                        p=ctx.new_page();errors=[];p.on('pageerror',lambda e: errors.append(str(e)))
                        qa.page_ready(p,path,qa.QUERY)
                        assert not loads and not qa.payloads(recorded)
                        p.locator('#ipd-consent button[data-consent="granted"]').click()
                        p.wait_for_function("!!window.google_tag_manager",timeout=15000)
                        p.evaluate("window.ipdAnalytics.setConsent('granted')")
                        commands=p.evaluate("dataLayer.map(x=>Array.from(x))")
                        assert len([x for x in commands if x[:2]==['event','page_view']])==1
                        assert len(loads)==1 and not errors,(engine,path,errors)
                        p.evaluate("mark=>{const a=document.createElement('a');a.href='https://wa.me/34613756211?text='+mark;a.addEventListener('click',e=>e.preventDefault());document.body.appendChild(a);a.click();}",qa.MARK)
                        p.wait_for_timeout(300)
                        assert p.evaluate("dataLayer.map(x=>Array.from(x)).some(x=>x[0]==='event'&&x[1]==='whatsapp_click')")
                        assert not post.profile(recorded)['sensitiveFields']
                        rows.append({'engine':engine,'case':'load_accept_contact','path':path,'passed':True})
                    finally:ctx.close()
                for method in ['getItem','setItem']:
                    ctx,recorded,loads=qa.context(browser,'built-privacy','unset',True)
                    try:
                        ctx.add_init_script("(()=>{const original=Storage.prototype."+method+";Storage.prototype."+method+"=function(k,...args){if(k==='ipd_google_consent_v1')throw new DOMException('Synthetic storage restriction','SecurityError');return original.call(this,k,...args);};})();")
                        p=ctx.new_page();qa.page_ready(p,'/multi-day-chauffeur-ibiza/')
                        p.locator('#ipd-consent button[data-consent="granted"]').click()
                        p.locator('input[name="ipd-stay-duration"][value="14"]').check()
                        p.locator('#ipd-stay-coverage').select_option(label='Full-day chauffeur')
                        p.locator('#ipd-stay-prepare').click()
                        draft=p.locator('#ipd-stay-message').input_value()
                        assert draft and '14 days' in draft
                        p.evaluate("document.dispatchEvent(new Event('visibilitychange'));window.dispatchEvent(new Event('pageshow'))")
                        p.wait_for_timeout(500)
                        assert not loads and not qa.payloads(recorded)
                        assert p.evaluate("window['ga-disable-G-BB9SWKE384']===true")
                        assert p.locator('#ipd-stay-message').input_value()==draft
                        rows.append({'engine':engine,'case':'storage_'+method+'_blocked','googleLoads':0,'collectionAttempts':0,'draftPreserved':True,'passed':True})
                    finally:ctx.close()
                ctx,recorded,loads=qa.context(browser,'built-privacy','unset',True)
                try:
                    p=ctx.new_page();qa.page_ready(p,'/privacy/')
                    p.locator('#ipd-consent button[data-consent="denied"]').click()
                    assert not loads
                    p.locator('a[data-reset-consent]').click()
                    p.locator('#ipd-consent button[data-consent="granted"]').click()
                    p.wait_for_function("!!window.google_tag_manager",timeout=15000)
                    p.wait_for_timeout(1000)
                    q=ctx.new_page();qa.page_ready(q,'/multi-day-chauffeur-ibiza/')
                    q.wait_for_function("!!window.google_tag_manager",timeout=15000)
                    q.locator('input[name="ipd-stay-duration"][value="14"]').check()
                    q.locator('#ipd-stay-coverage').select_option(label='Full-day chauffeur')
                    q.locator('#ipd-stay-prepare').click();draft=q.locator('#ipd-stay-message').input_value()
                    before={c['name'] for c in ctx.cookies()}
                    assert {'_ga','_ga_BB9SWKE384'}<=before,(engine,before)
                    p.evaluate("window.__ipdSameDocument=true")
                    p.locator('a[data-reset-consent]').click()
                    q.wait_for_function("window['ga-disable-G-BB9SWKE384']===true")
                    assert p.evaluate('window.__ipdSameDocument===true')
                    assert q.locator('#ipd-stay-message').input_value()==draft
                    assert not ({'_ga','_ga_BB9SWKE384'} & {c['name'] for c in ctx.cookies()})
                    start=len(recorded)
                    q.evaluate("gtag('event','ipd_after_withdrawal',{page_location:'https://ibizaprivatedrivers.com/'});window.dispatchEvent(new Event('pagehide'))")
                    q.wait_for_timeout(1000)
                    assert not any(d.get('en')=='ipd_after_withdrawal' for d in qa.payloads(recorded[start:]))
                    rows.append({'engine':engine,'case':'actual_privacy_controls_and_cross_tab','cookiesRemoved':True,'draftPreserved':True,'passed':True})
                    qa.page_ready(q,'/airport-transfers/')
                    assert q.evaluate("window['ga-disable-G-BB9SWKE384']===true")
                    assert q.locator('#ipd-consent').count()==1
                    rows.append({'engine':engine,'case':'navigation_after_withdrawal','passed':True})
                finally:ctx.close()
                print('PASS_ENGINE_EXTRAS',engine,sum(1 for r in rows if r['engine']==engine),flush=True)
            finally:browser.close()
    Path('qa-results/current-head-extra.json').write_text(json.dumps({'head':HEAD,'rows':rows,'externalBrowserRequestsForwarded':0,'releaseApproved':False},indent=2))
    print('PASS_ADDITIONAL_BROWSER_CASES',json.dumps({'head':HEAD,'count':len(rows),'engines':['chromium','firefox','webkit'],'externalBrowserRequestsForwarded':0,'releaseApproved':False}),flush=True)

if __name__=='__main__':
    {'refs':refs,'source':source,'static':post.static,'download-tag':qa.download_tag,'regression':regression,'extra':extra}[sys.argv[1]]()
