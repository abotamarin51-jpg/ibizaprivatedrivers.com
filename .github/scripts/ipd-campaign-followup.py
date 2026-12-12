"""Preparation only: preserve explicit, filtered UTM context and seal one privacy candidate.
No ref/PR changes, merge, deployment, notification or GA4 writes. Object creation is a separate job.
"""
import hashlib, importlib.util, json, os, re, subprocess, sys, tempfile, urllib.request
from pathlib import Path
spec=importlib.util.spec_from_file_location('post_settings',Path(__file__).with_name('ipd-post-ga4-settings.py'))
post=importlib.util.module_from_spec(spec);spec.loader.exec_module(post)
FRAGMENT=r'''  // Campaign labels must be managed without personal data; syntax is not a PII classifier.
  // Read only six standard UTM fields after consent. Never forward arbitrary query parameters.
  function campaignContext() {
    var mapping = {utm_source:'campaign_source', utm_medium:'campaign_medium',
      utm_campaign:'campaign_name', utm_id:'campaign_id',
      utm_content:'campaign_content', utm_term:'campaign_term'};
    var out = {};
    try {
      var params = new URLSearchParams(window.location.search);
      Object.keys(mapping).forEach(function (key) {
        var entries = params.getAll(key);
        if (entries.length !== 1) return;
        var value = entries[0].trim();
        if (!/^[\p{L}\p{N}][\p{L}\p{N}._ -]{0,99}$/u.test(value)) return;
        if (/(?:\p{N}[ .-]*){7}/u.test(value)) return;
        out[mapping[key]] = value;
      });
    } catch (error) {}
    return out;
  }
'''

def prepare():
    assert post.qa.git('-C','control','rev-parse','HEAD')=='46b2623b3683412bf7d25ae742d81d338b82bc11'
    post.materialize()
    for folder in ['privacy','combined']:
        f=Path(folder)/'assets/ipd-analytics-bootstrap.js';old=f.read_text()
        assert hashlib.sha256(old.encode()).hexdigest()=='9da7c2c3a2e53253efa1f4528001175b9e19f5d251e3eac767691f925e799e46'
        assert old.count('  function context() {')==1 and old.count('      var options = context();')==1
        new=old.replace('  function context() {',FRAGMENT+'  function context() {')
        new=new.replace('      var options = context();','      var options = context();\n      var campaign = campaignContext();\n      Object.keys(campaign).forEach(function (name) { options[name] = campaign[name]; });')
        f.write_text(new)
    code=r'''const fs=require('fs'),assert=require('node:assert/strict');
const source=fs.readFileSync('privacy/assets/ipd-analytics-bootstrap.js','utf8');new Function(source);
const win={location:{search:''}};
const f=new Function('window',source.slice(source.indexOf('  function campaignContext()'),source.indexOf('  function context()'))+';return campaignContext;')(win);
let count=0;function test(s,e){win.location.search=s;assert.deepEqual(f(),e);count++;}
test('?utm_source=ipd_qa&utm_medium=email&utm_campaign=ipd_2027',{campaign_source:'ipd_qa',campaign_medium:'email',campaign_name:'ipd_2027'});
test('?utm_id=summer-2027&utm_content=hero_a&utm_term=private+chauffeur',{campaign_id:'summer-2027',campaign_content:'hero_a',campaign_term:'private chauffeur'});
test('?text=PRIVATE&body=PRIVATE&subject=PRIVATE&message=PRIVATE',{});
test('?utm_source=hello%40example.invalid',{});
test('?utm_campaign=hello%2540example.invalid',{});
test('?utm_campaign=1234567890',{});
test('?utm_campaign=123+456+789',{});
test('?utm_campaign=https%3A%2F%2Fexample.invalid%2Fsecret',{});
test('?utm_source=a&utm_source=b',{});
test('?utm_campaign='+ 'a'.repeat(101),{});
test('?utm_source=safe&message=PRIVATE&utm_medium=organic',{campaign_source:'safe',campaign_medium:'organic'});
test('?gclid=synthetic-ad-id&fbclid=synthetic-social-id',{});
test('?utm_campaign=%C3%89t%C3%A9+2027',{campaign_name:'Été 2027'});
test('?utm_campaign=صيف_2027',{campaign_name:'صيف_2027'});
test('?utm_campaign=١٢٣٤٥٦٧٨٩',{});
test('',{});
console.log('PASS '+count+' campaign input tests; no analytics requests');'''
    Path('qa-results/campaign-unit.js').write_text(code)
    subprocess.run(['node','qa-results/campaign-unit.js'],check=True)
    Path('qa-results/final-source-hashes.json').write_text(json.dumps(post.prep.hashes(Path('privacy')),sort_keys=True))
    print('PASS_CAMPAIGN_PREPARATION',hashlib.sha256(Path('privacy/assets/ipd-analytics-bootstrap.js').read_bytes()).hexdigest())

def browser():
    post.browser_tests()
    result=json.loads(Path('qa-results/post-ga4-result.json').read_text())
    values=result['attribution']['built-privacy']
    assert 'ipd_qa' in values['campaignSource'] and 'email' in values['campaignMedium'] and 'ipd_2027' in values['campaignName'], 'Explicit UTM context missing in real library'
    assert not any('Manual UTM' in p for p in result['pending'])
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        try:
            ctx,recorded,loads=post.qa.context(b,'built-privacy','granted',True);p=ctx.new_page()
            try:
                query='?utm_source='+post.qa.MARK+'%40example.invalid&utm_campaign='+post.qa.MARK+'%2540example.invalid&message='+post.qa.MARK
                post.qa.page_ready(p,'/',query);p.wait_for_timeout(6800)
                p.evaluate("window.dispatchEvent(new Event('pagehide'))");p.wait_for_timeout(300)
                rejected=post.profile(recorded)
                assert not rejected['sensitiveFields'] and not rejected['campaignSource'] and not rejected['campaignName'],rejected
            finally:ctx.close()
        finally:b.close()
    result['campaignMappingVerified']=True
    result['emailAndDoubleEncodedCampaignRejected']=True
    result['pending'].append('Conservative UTM filter requires owner review: free-form/special-character campaign values may be omitted; campaign labels must never contain personal data.')
    Path('qa-results/post-ga4-final.json').write_text(json.dumps(result,indent=2))
    print('PASS_REAL_CAMPAIGN_AND_PRIVACY',json.dumps({'campaignSource':values['campaignSource'],'campaignMedium':values['campaignMedium'],'campaignName':values['campaignName'],'sensitiveFields':values['sensitiveFields'],'negativeCampaignTest':True,'releaseReady':False}))

def tree():
    root=Path('privacy');before=post.prep.hashes(Path('baseline'));after=post.prep.hashes(root)
    assert after==json.loads(Path('qa-results/final-source-hashes.json').read_text())
    assert len(before)==140 and len(after)==141 and not(set(before)-set(after))
    changed=sorted(p for p in after if before.get(p)!=after[p])
    assert len(changed)==111
    mode={}
    for line in post.qa.git('-C','baseline','ls-tree','-r',post.BASE).splitlines():
        info,path=line.split('\t',1);mode[path]=info.split()[0]
    with tempfile.TemporaryDirectory() as td:
        env=dict(os.environ,GIT_DIR=str(Path('baseline/.git').resolve()),GIT_INDEX_FILE=str(Path(td)/'index'))
        subprocess.run(['git','read-tree',post.BASE],env=env,check=True)
        for path in changed:
            sha=subprocess.check_output(['git','hash-object','-w','--stdin'],input=(root/path).read_bytes(),env=env).decode().strip()
            subprocess.run(['git','update-index','--add','--cacheinfo',mode.get(path,'100644'),sha,path],env=env,check=True)
        result=subprocess.check_output(['git','write-tree'],env=env).decode().strip()
    return result,changed,mode

def seal():
    result=json.loads(Path('qa-results/post-ga4-final.json').read_text())
    assert result['campaignMappingVerified'] and result['externalBrowserRequestsForwarded']==0
    post.refs()
    sha,changed,_=tree()
    with open(os.environ['GITHUB_OUTPUT'],'a') as f:f.write('tree='+sha+'\n')
    print('VALIDATED_PRIVACY_TREE',json.dumps({'tree':sha,'base':post.BASE,'sourceFiles':141,'changedFiles':len(changed),'releaseReady':False}))

def create_objects():
    prepare();sha,changed,modes=tree()
    assert sha==os.environ['VALIDATED_TREE'] and re.fullmatch('[0-9a-f]{40}',sha)
    post.refs()
    def write(path,value):
        req=urllib.request.Request('https://api.github.com/repos/'+post.REPO+'/'+path,data=json.dumps(value,ensure_ascii=False).encode(),headers={'Accept':'application/vnd.github+json','Content-Type':'application/json','Authorization':'Bearer '+os.environ['GH_TOKEN'],'User-Agent':'IPD-Isolated-Draft-Preparation'})
        with urllib.request.urlopen(req,timeout=60) as r:return json.load(r)
    entries=[{'path':p,'mode':modes.get(p,'100644'),'type':'blob','content':(Path('privacy')/p).read_text()} for p in changed]
    t=write('git/trees',{'base_tree':'e953b30898588282bb7e9f3fc4bb1b382cbd999b','tree':entries})
    assert t['sha']==sha,'STOP remote tree differs from tested tree'
    c=write('git/commits',{'message':'Draft only: consent-first Analytics, privacy-minimized contacts, cookie withdrawal and filtered UTM attribution on PR66','tree':sha,'parents':[post.BASE]})
    assert c['tree']['sha']==sha
    post.refs()
    print('DRAFT_PRIVACY_OBJECT_CREATED',json.dumps({'sha':c['sha'],'tree':sha,'base':post.BASE,'changedFiles':len(changed),'branchUpdates':0,'deployments':0,'releaseReady':False}))

if __name__=='__main__':
    {'prepare':prepare,'browser':browser,'seal':seal,'objects':create_objects}[sys.argv[1]]()
