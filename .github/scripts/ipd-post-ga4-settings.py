"""QA only: reproduce one privacy candidate on published PR66 after owner GA4 UI changes.
No merge, deploy, notification, GA4 write or analytics collection. Browser traffic is local/aborted.
"""
import collections, hashlib, json, os, re, shutil, subprocess, sys, urllib.request
from pathlib import Path
from urllib.parse import urlsplit
BASE='260f5e71f508224488194e335a78e01a17fcc831'
REPO='abotamarin51-jpg/ibizaprivatedrivers.com'
PROTECTED={46:'fdd221a4bedc15c7b8c128bbb2664e38969f7116',57:'e0c9358c14f65d14dd28808c8483e3969321e9e1',60:'17389a9799dd2c12ec84ae49b464bcef0fabebc8',61:'d67fccc88ecdd1283dbce011c68df133d43488db',62:'ed45fb14dab4d1bd425920d660749be120355d4e',65:'46b2623b3683412bf7d25ae742d81d338b82bc11'}
sys.path.insert(0,str(Path('previous-qa/.github/scripts').resolve()))
import ipd_deep_qa_20261212 as qa
import ipd_withdrawal_followup_20261212 as withdrawal
import ipd_cookie_event_gate_20261212 as cookies
import prepare as prep

def api(path):
    req=urllib.request.Request('https://api.github.com/repos/'+REPO+'/'+path,headers={'Accept':'application/vnd.github+json','Authorization':'Bearer '+os.environ['GH_TOKEN'],'User-Agent':'IPD-ReadOnly-Privacy-QA'})
    with urllib.request.urlopen(req,timeout=25) as r:return json.load(r)

def refs():
    assert api('git/ref/heads/main')['object']['sha']==BASE,'STOP main moved'
    for number,sha in PROTECTED.items():
        p=api('pulls/'+str(number))
        assert p['head']['sha']==sha and p['state']=='open' and p['draft'] and not p['merged'], 'STOP protected PR changed '+str(number)
    p=api('pulls/66');assert p['merged'] and p['merge_commit_sha']==BASE
    print('PASS_PROTECTED_REFS',json.dumps({'main':BASE,'drafts':PROTECTED,'published66':True}))

def materialize():
    refs()
    root=Path('baseline')
    assert qa.git('-C',str(root),'rev-parse','HEAD')==BASE
    assert qa.git('-C','previous-qa','rev-parse','HEAD')=='48ed7c10ffb54d8a4844ff2895689ab88b41615c'
    assert qa.git('-C','control','rev-parse','HEAD')==prep.CONTROL if hasattr(prep,'CONTROL') else True
    prep.BASE=BASE
    prep.prepare(root,Path('privacy'),'privacy')
    shutil.copytree('privacy','combined')
    withdrawal.patch();cookies.patch()
    old="      window.location.reload();\n      return;"
    new="      // Preserve the customer's enquiry draft when withdrawing consent.\n      var oldBanner = document.getElementById('ipd-consent');\n      if (oldBanner) oldBanner.remove();\n      var oldStyle = document.getElementById('ipd-consent-style');\n      if (oldStyle) oldStyle.remove();\n      addConsentBanner();\n      return;"
    for folder in ['privacy','combined']:
        f=Path(folder)/'analytics.js';text=f.read_text()
        assert text.count(old)==1
        f.write_text(text.replace(old,new))
        subprocess.run(['node','--check',str(f)],check=True)
    before=prep.hashes(root);after=prep.hashes(Path('privacy'))
    assert len(before)==140 and len(after)==141
    assert set(after)-set(before)=={'assets/ipd-analytics-bootstrap.js'} and not(set(before)-set(after))
    changed=sorted(p for p in after if before.get(p)!=after[p])
    for path in changed:
        if path in ['analytics.js','assets/ipd-analytics-bootstrap.js']:continue
        assert path.endswith('.html')
        assert qa.replace_head((root/path).read_text())==(Path('privacy')/path).read_text(), 'non-bootstrap page change '+path
    for path in ['sitemap.xml','sitemap-priority.xml','robots.txt','llms.txt','llms-full.txt','conductor-privado-ibiza.md']:
        assert (root/path).read_bytes()==(Path('privacy')/path).read_bytes()
    manifest={'base':BASE,'sourceFiles':141,'changedPaths':changed,'hashes':after,'bootstrapSHA256':hashlib.sha256(Path('privacy/assets/ipd-analytics-bootstrap.js').read_bytes()).hexdigest(),'releaseReady':False}
    Path('qa-results/privacy-on-pr66.json').write_text(json.dumps(manifest,indent=2))
    print('PASS_SOURCE_SCOPE',json.dumps({'base':BASE,'sourceFiles':141,'changedFiles':len(changed),'bootstrapSHA256':manifest['bootstrapSHA256'],'onlyChanges':'early-loader replacement, PR60 manual contacts, consent/cookie cleanup and no-reload reset','protectedBusinessContent':True,'sitemapDatesUnchanged':True}))

def static():
    from verify import Meta
    import xml.etree.ElementTree as ET
    a,b=Path('built-baseline'),Path('built-privacy')
    paths=[]
    for name,n in [('sitemap.xml',99),('sitemap-priority.xml',33)]:
        assert (a/name).read_bytes()==(b/name).read_bytes()
        locs=[x.text for x in ET.parse(b/name).getroot().findall('{*}url/{*}loc')]
        assert len(locs)==len(set(locs))==n
        if n==99:paths=locs
    for url in paths:
        p=urlsplit(url).path.lstrip('/')
        if not p or p.endswith('/'):p+='index.html'
        x,y=Meta((a/p).read_text()),Meta((b/p).read_text())
        assert x.canonical==y.canonical==[url] and x.alt==y.alt and x.blocks==y.blocks,p
    print('PASS_BUILD 99 routes, 33 priority URLs, identical sitemaps and JSON-LD, canonical/hreflang preserved')

def profile(recorded):
    data=qa.payloads(recorded)
    return {'transportAttempts':dict(collections.Counter(d.get('en','unknown') for d in data)), 'logicalEvents':dict(collections.Counter(k[0] for k in {(d.get('en','unknown'),d.get('_s',''),d.get('dl','')) for d in data})), 'sensitiveFields':sorted({k for d in data for k,v in d.items() if qa.MARK in v}), 'manualLinkURLPresent':any(d.get('en') in ['whatsapp_click','email_click','phone_click'] and any('link_url' in k for k in d) for d in data),'locations':sorted({d.get('dl','') for d in data}),'campaignSource':sorted({d['cs'] for d in data if d.get('cs')}),'campaignMedium':sorted({d['cm'] for d in data if d.get('cm')}),'campaignName':sorted({d['cn'] for d in data if d.get('cn')})}

PATHS=['/','/multi-day-chauffeur-ibiza/','/fr/transfert-jet-prive-ibiza/','/de/privatjet-transfer-ibiza/','/ar/private-jet-transfer-ibiza/','/conductor-privado-ibiza/']

def browser_tests():
    from playwright.sync_api import sync_playwright
    result={'base':BASE,'externalBrowserRequestsForwarded':0,'releaseReady':False,'consentCases':[],'contacts':[],'withdrawal':[],'pending':[]}
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            for path in PATHS:
                for state in ['unset','denied']:
                    ctx,recorded,loads=qa.context(browser,'built-privacy',state,True);p=ctx.new_page()
                    try:
                        qa.page_ready(p,path,qa.QUERY);p.wait_for_timeout(350)
                        assert not loads and not qa.payloads(recorded), 'Google loaded before consent'
                        result['consentCases'].append({'path':path,'state':state,'googleLoads':0,'collectionAttempts':0})
                    finally:ctx.close()
            for path in PATHS:
                ctx,recorded,loads=qa.context(browser,'built-privacy','unset',True);p=ctx.new_page()
                try:
                    qa.page_ready(p,path,qa.QUERY)
                    p.locator('#ipd-consent button[data-consent="granted"]').click();p.wait_for_timeout(2200)
                    for channel,href in [('whatsapp','https://wa.me/34613756211?text='+qa.MARK),('email','mailto:synthetic@example.invalid?subject='+qa.MARK+'&body='+qa.MARK),('phone','tel:+0000000000')]:
                        p.evaluate("([channel,href])=>{let a=document.createElement('a');a.id='ipd-qa-'+channel;a.href=href;a.textContent='Synthetic '+channel;a.addEventListener('click',e=>e.preventDefault());document.body.appendChild(a);}",[channel,href])
                        p.locator('#ipd-qa-'+channel).click()
                    p.wait_for_timeout(6700);p.evaluate("window.dispatchEvent(new Event('pagehide'))");p.wait_for_timeout(400)
                    out=profile(recorded)
                    assert not out['sensitiveFields'],(path,out)
                    assert not out['manualLinkURLPresent'],(path,out)
                    assert not out['transportAttempts'].get('click'), 'Automatic outbound still active'
                    assert all(out['transportAttempts'].get(e) for e in ['page_view','whatsapp_click','email_click','phone_click']), (path,out)
                    assert out['logicalEvents']['page_view']==1,(path,out)
                    assert len(loads)==1
                    result['contacts'].append({'path':path,**out})
                    print('PASS_LIVE_TAG_CONTACT',json.dumps({'path':path,**out}))
                finally:ctx.close()
            for scenario in ['reset_button','cross_tab_reset']:
                ctx,recorded,loads=qa.context(browser,'built-privacy','unset',True);p=ctx.new_page()
                try:
                    qa.page_ready(p,'/multi-day-chauffeur-ibiza/')
                    p.locator('#ipd-consent button[data-consent="granted"]').click();p.wait_for_timeout(2200)
                    p.locator('input[name="ipd-stay-duration"][value="14"]').check()
                    p.locator('#ipd-stay-coverage').select_option(label='Full-day chauffeur')
                    p.locator('#ipd-stay-prepare').click();draft=p.locator('#ipd-stay-message').input_value()
                    assert {'_ga','_ga_BB9SWKE384'}<={c['name'] for c in ctx.cookies()}
                    p.evaluate("localStorage.setItem('ipd_test_draft','keep');document.cookie='ipd_essential=keep; Path=/; Secure';")
                    target=p
                    if scenario=='cross_tab_reset':
                        target=ctx.new_page();qa.page_ready(target,'/privacy/');target.wait_for_timeout(600)
                    target.evaluate("()=>{let a=document.createElement('a');a.id='qa-real-reset';a.href='#';a.setAttribute('data-reset-consent','');a.textContent='Reset analytics';document.body.appendChild(a);}")
                    target.locator('#qa-real-reset').click()
                    p.wait_for_function("window['ga-disable-G-BB9SWKE384']===true")
                    start=len(recorded)
                    p.evaluate("gtag('event','ipd_after_withdrawal',{page_location:'https://ibizaprivatedrivers.com/'});window.dispatchEvent(new Event('pagehide'));")
                    p.wait_for_timeout(2200)
                    after={c['name'] for c in ctx.cookies()}
                    assert not after&{'_ga','_ga_BB9SWKE384'}
                    assert 'ipd_essential' in after and p.evaluate("localStorage.getItem('ipd_test_draft')")=='keep'
                    assert p.locator('#ipd-stay-message').input_value()==draft
                    assert not any(d.get('en')=='ipd_after_withdrawal' for d in qa.payloads(recorded[start:]))
                    result['withdrawal'].append({'scenario':scenario,'cookiesRemoved':True,'draftPreserved':True,'postWithdrawalSyntheticEventBlocked':True})
                    if scenario=='reset_button':
                        oldloads=len(loads)
                        p.locator('#ipd-consent button[data-consent="granted"]').click();p.wait_for_timeout(1000)
                        assert len(loads)==oldloads
                        assert p.evaluate("dataLayer.map(x=>Array.from(x)).filter(x=>x[0]==='event'&&x[1]==='page_view').length")==1
                        result['repeatConsentNoDoublePageview']=True
                finally:ctx.close()
            # Attribution observation uses only synthetic campaign codes; no production collection.
            attribution={}
            for folder in ['built-baseline','built-privacy']:
                ctx,recorded,loads=qa.context(browser,folder,'granted',True);p=ctx.new_page()
                try:
                    qa.page_ready(p,'/', '?utm_source=ipd_qa&utm_medium=email&utm_campaign=ipd_2027')
                    p.wait_for_timeout(6800);p.evaluate("window.dispatchEvent(new Event('pagehide'))");p.wait_for_timeout(300)
                    attribution[folder]=profile(recorded)
                finally:ctx.close()
            result['attribution']=attribution
            a=attribution['built-privacy']
            if not ('ipd_qa' in a['campaignSource'] and 'email' in a['campaignMedium'] and 'ipd_2027' in a['campaignName']):
                result['pending'].append('Manual UTM source/medium/campaign not proven preserved by current canonical-only bootstrap. Do not publish until attribution is resolved.')
            result['pending']+=['Paid click IDs and real cross-channel attribution not certified.','No independent native mobile app testing.','Full release approval required; this QA does not publish.']
        finally:browser.close()
    Path('qa-results/post-ga4-result.json').write_text(json.dumps(result,indent=2))
    print('POST_GA4_OBSERVATION_COMPLETE',json.dumps(result))

if __name__=='__main__':
    {'prepare':materialize,'static':static,'download-tag':qa.download_tag,'browser':browser_tests,'refs':refs}[sys.argv[1]]()
