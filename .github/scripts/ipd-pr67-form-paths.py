"""Focused read-only PR67 form/search-path QA. No publication or real analytics/message delivery.
Use the exact existing candidate and the browser guard that fulfills locally or aborts.
"""
import importlib.util,json,re,sys
from datetime import date,timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import xml.etree.ElementTree as ET
spec=importlib.util.spec_from_file_location('exact',Path(__file__).with_name('ipd-pr67-exact.py'))
exact=importlib.util.module_from_spec(spec);spec.loader.exec_module(exact)
post=exact.post;qa=post.qa

def inventory():
    root=Path('built-privacy');out={'forms':[],'searchInputs':[],'downloadLinks':[],'videoPlayers':[],'historyAPI':[]}
    class Inspect(HTMLParser):
        def __init__(self,path):super().__init__();self.path=path
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if tag=='form':out['forms'].append({'path':self.path,'id':a.get('id',''),'action':a.get('action','')})
            if tag=='input' and (a.get('type')=='search' or a.get('name') in ['q','s','search','query','keyword']):out['searchInputs'].append(self.path)
            if tag=='a' and re.search(r'\.(?:pdf|zip|docx?|xlsx?|pptx?|csv|txt|rtf)$',urlsplit(a.get('href','')).path,re.I):out['downloadLinks'].append({'path':self.path,'href':a.get('href','')})
            if tag=='video' or (tag=='iframe' and any(v in a.get('src','') for v in ['youtube','youtu.be','vimeo'])):out['videoPlayers'].append(self.path)
    for loc in ET.parse(root/'sitemap.xml').getroot().findall('{*}url/{*}loc'):
        path=urlsplit(loc.text).path.lstrip('/')
        if not path or path.endswith('/'):path+='index.html'
        text=(root/path).read_text();Inspect(path).feed(text)
        if re.search(r'history\s*\.\s*(?:pushState|replaceState)\s*\(',text):out['historyAPI'].append(path)
    Path('qa-results/measurement-inventory.json').write_text(json.dumps(out,indent=2))
    print('MEASUREMENT_INVENTORY',json.dumps(out),flush=True)
    assert {(f['path'],f['id']) for f in out['forms']}=={('airport-transfers/index.html','ipd-airport-quote-form')},'Unexpected additional form: review before release'
    return out

def browser():
    from playwright.sync_api import sync_playwright
    result={'head':exact.HEAD,'inventory':inventory(),'forms':[],'searchQueries':[],'externalBrowserRequestsForwarded':0,'failures':[],'releaseApproved':False}
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        try:
            for choice in ['denied','granted']:
                ctx,recorded,loads=qa.context(b,'built-privacy','unset',True)
                try:
                    p=ctx.new_page();qa.page_ready(p,'/airport-transfers/',qa.QUERY)
                    p.locator('#ipd-consent button[data-consent="'+choice+'"]').click()
                    if choice=='granted':p.wait_for_function('!!window.google_tag_manager',timeout=15000)
                    p.locator('#ipd-quote-date').fill((date.today()+timedelta(days=30)).isoformat())
                    p.locator('#ipd-quote-time').fill('12:00')
                    p.locator('#ipd-quote-flight').fill(qa.MARK)
                    p.locator('#ipd-quote-destination').fill(qa.MARK)
                    p.locator('#ipd-quote-luggage').select_option(label='1–2 bags')
                    p.locator('#ipd-quote-notes').fill(qa.MARK+' synthetic@example.invalid')
                    p.locator('#ipd-airport-quote-form button[type="submit"]').click()
                    p.wait_for_timeout(6800)
                    p.evaluate("window.dispatchEvent(new Event('pagehide'))");p.wait_for_timeout(300)
                    href=p.locator('#ipd-quote-fallback').get_attribute('href')
                    assert qa.MARK in parse_qs(urlsplit(href).query)['text'][0]
                    blocked_handoff=[r for r in recorded if urlsplit(r['url']).hostname=='wa.me']
                    assert blocked_handoff,'Expected isolated WhatsApp handoff was not observed'
                    observed=post.profile(recorded)
                    row={'consent':choice,'quotePreserved':True,'whatsappHandoffBlocked':True,**observed}
                    result['forms'].append(row)
                    if choice=='denied' and (loads or qa.payloads(recorded)):result['failures'].append('Form measured without consent')
                    if choice=='granted' and not observed['transportAttempts'].get('airport_quote_whatsapp_open'):result['failures'].append('Expected manual airport quote event missing')
                    if observed['sensitiveFields']:result['failures'].append('Form sensitive marker in '+','.join(observed['sensitiveFields']))
                    print('FORM_PATH_OBSERVATION',json.dumps(row),flush=True)
                finally:ctx.close()
            for key in ['q','s']:
                ctx,recorded,loads=qa.context(b,'built-privacy','unset',True)
                try:
                    p=ctx.new_page();qa.page_ready(p,'/', '?'+key+'='+qa.MARK+'&text='+qa.MARK)
                    p.locator('#ipd-consent button[data-consent="granted"]').click()
                    p.wait_for_timeout(6800);p.evaluate("window.dispatchEvent(new Event('pagehide'))");p.wait_for_timeout(300)
                    row={'syntheticQueryKey':key,**post.profile(recorded)}
                    result['searchQueries'].append(row)
                    if row['sensitiveFields']:result['failures'].append('Search marker in '+','.join(row['sensitiveFields']))
                    print('SEARCH_QUERY_OBSERVATION',json.dumps(row),flush=True)
                finally:ctx.close()
        finally:b.close()
    Path('qa-results/form-search-result.json').write_text(json.dumps(result,indent=2))
    print('FORM_SEARCH_RESULT',json.dumps(result),flush=True)
    assert not result['failures'],'STOP: '+str(result['failures'])

if __name__=='__main__':
    {'source':exact.source,'static':post.static,'download-tag':qa.download_tag,'browser':browser,'refs':exact.refs}[sys.argv[1]]()
