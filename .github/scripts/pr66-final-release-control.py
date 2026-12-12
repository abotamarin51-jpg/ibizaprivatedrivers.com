"""Owner-authorized PR66 date preparation. Only creates unreachable Git objects.
No ref/branch update, merge, deployment, IndexNow or GA4 write is implemented here.
"""
from __future__ import annotations
import hashlib, json, os, re, subprocess, sys, urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
REPO='abotamarin51-jpg/ibizaprivatedrivers.com'
BASE='accb7ce9415d4a1c85b2f62892262bf302689cc5'
HEAD='ca6b34c49c7ac20027b3bff54942036a95f89488'
DATE='2026-12-12'
BRANCH='qa/2026-12-12-ipd-pr66-owner-approved'
PROTECTED={46:'fdd221a4bedc15c7b8c128bbb2664e38969f7116',57:'e0c9358c14f65d14dd28808c8483e3969321e9e1',60:'17389a9799dd2c12ec84ae49b464bcef0fabebc8',61:'d67fccc88ecdd1283dbce011c68df133d43488db',62:'ed45fb14dab4d1bd425920d660749be120355d4e',65:'46b2623b3683412bf7d25ae742d81d338b82bc11'}
PAGES=['ar/private-chauffeur-ibiza/index.html','chauffeur-service/index.html','conductor-privado-ibiza.md','de/privatchauffeur-ibiza/index.html','fr/chauffeur-prive-ibiza/index.html','mercedes-v-class-ibiza/index.html','multi-day-chauffeur-ibiza/index.html','villa-transfers/index.html','yacht-transfers/index.html']
PATHS=PAGES+['sitemap.xml','sitemap-priority.xml']
ROOT=Path.cwd()
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k): return None

def require(ok,message):
    if not ok: raise RuntimeError('STOP: '+message)

def api(path,payload=None):
    require(not path.startswith('/') and '..' not in path,'Invalid API path')
    if payload is not None:
        require(path in ('git/trees','git/commits'),'Writes limited to new Git objects')
    data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode('utf-8')
    req=urllib.request.Request('https://api.github.com/repos/'+REPO+('/'+path if path else ''),data=data,headers={'Accept':'application/vnd.github+json','Authorization':'Bearer '+os.environ['GH_TOKEN'],'Content-Type':'application/json','User-Agent':'IPD-authorized-PR66-validation'},method='GET' if data is None else 'POST')
    with urllib.request.build_opener(NoRedirect).open(req,timeout=40) as response:
        require(response.status==(200 if data is None else 201),'Unexpected API status')
        return json.load(response)

def git(root,*args,env=None,data=None):
    return subprocess.check_output(['git','-C',str(root),*args],env=env,input=data,stderr=subprocess.PIPE).decode().strip()

def hashes(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and '.git' not in p.relative_to(root).parts}

def preflight():
    require(datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()==DATE,'Publication date changed')
    require(os.environ.get('GITHUB_REPOSITORY')==REPO and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH,'Unexpected QA context')
    r=api('')
    require(r['private'] is False and r['default_branch']=='main','Repository visibility/default changed')
    require(api('branches/main')['commit']['sha']==BASE,'main moved')
    p=api('pulls/66')
    require(p['state']=='open' and not p['merged'] and p['draft'] and p['head']['sha']==HEAD and p['base']['ref']=='main','PR66 changed')
    for number,sha in PROTECTED.items():
        p=api('pulls/'+str(number))
        require(p['state']=='open' and p['draft'] and not p['merged'] and p['head']['sha']==sha,'Protected PR changed: '+str(number))
    for number,sha in ((63,'cbb55583da20051ade3a517ad694ec9ad7a1c3aa'),(64,BASE)):
        p=api('pulls/'+str(number));require(p['merged'] and p['merge_commit_sha']==sha,'Published PR changed')
    print('PASS_PREFLIGHT',json.dumps({'main':BASE,'pr66':HEAD,'protected':PROTECTED,'date':DATE,'visibility':'public'}),flush=True)

def objects():
    preflight()
    source=ROOT/'candidate';dated=ROOT/'dated-rehearsal'
    report=json.loads((ROOT/'qa-results/source.json').read_text())
    require(report['candidate']==HEAD and report['base']==BASE and report['simulation_date']==DATE,'Source evidence mismatch')
    require(git(source,'rev-parse','HEAD')==HEAD and not git(source,'status','--porcelain'),'Original source changed')
    before,after=hashes(source),hashes(dated)
    require(len(before)==140 and set(before)==set(after),'Source file set changed')
    require({p for p in before if before[p]!=after[p]}==set(PATHS),'Unexpected source differences')
    manifest=report['manifest']['files']
    require({x['path'] for x in manifest}==set(PATHS),'Manifest scope changed')
    for item in manifest:
        require(before[item['path']]==item['before_sha256'] and after[item['path']]==item['after_sha256'],'Manifest content mismatch')
    index=str((ROOT/'qa-results/final.index').resolve());env={**os.environ,'GIT_INDEX_FILE':index}
    git(source,'read-tree',HEAD,env=env)
    entries=[]
    for path in sorted(PATHS):
        raw=(dated/path).read_bytes();blob=git(source,'hash-object','-w','--stdin',data=raw)
        git(source,'update-index','--add','--cacheinfo','100644,'+blob+','+path,env=env)
        entries.append({'path':path,'mode':'100644','type':'blob','content':raw.decode('utf-8')})
    local_tree=git(source,'write-tree',env=env)
    original_tree=git(source,'rev-parse',HEAD+'^{tree}')
    remote_tree=api('git/trees',{'base_tree':original_tree,'tree':entries})['sha']
    require(local_tree==remote_tree,'Remote tree differs from validated local content')
    message='PR66 authorized final preparation: synchronize actual 2026-12-12 modification dates\n\nOwner approved commercial copy and release on 12 December 2026. Nine page dateModified values, nine general and eight priority sitemap lastmod entries only. Retain all 99/33 URLs, GA4 settings, Analytics code, selector and other drafts. This object alone does not publish or update a branch.'
    commit=api('git/commits',{'message':message,'tree':remote_tree,'parents':[HEAD]})
    require(commit['tree']['sha']==local_tree and [p['sha'] for p in commit['parents']]==[HEAD],'Final commit metadata mismatch')
    result={'final_sha':commit['sha'],'final_tree':local_tree,'parent':HEAD,'base':BASE,'effective_date':DATE,'files':sorted(PATHS),'source_files':140,'branch_updates':0}
    (ROOT/'qa-results/final-objects.json').write_text(json.dumps(result,indent=2))
    with open(os.environ['GITHUB_OUTPUT'],'a') as out:
        out.write('final_sha='+commit['sha']+'\nfinal_tree='+local_tree+'\n')
    print('FINAL_OBJECTS_ONLY',json.dumps(result),flush=True)

def verify():
    final=os.environ['FINAL_SHA'];tree=os.environ['FINAL_TREE']
    require(re.fullmatch('[0-9a-f]{40}',final) and re.fullmatch('[0-9a-f]{40}',tree),'Invalid object IDs')
    source=ROOT/'candidate';dated=ROOT/'dated-rehearsal';expected=ROOT/'expected-dated'
    require(git(source,'rev-parse','HEAD')==HEAD,'Original PR mismatch')
    require(git(dated,'rev-parse','HEAD')==final and git(dated,'rev-parse','HEAD^{tree}')==tree,'Wrong exact final checkout')
    require(git(dated,'show','-s','--format=%P','HEAD')==HEAD,'Final parent changed')
    require(not git(dated,'status','--porcelain'),'Final checkout dirty')
    require(hashes(dated)==hashes(expected) and len(hashes(dated))==140,'Final commit not byte-identical to approved content plus exact dates')
    print('PASS_EXACT_FINAL_COMMIT',json.dumps({'sha':final,'tree':tree,'files':140,'byte_identical':True}),flush=True)

def seal():
    verify();preflight()
    build=json.loads((ROOT/'qa-results/build.json').read_text())
    browser=json.loads((ROOT/'qa-results/browser.json').read_text())
    require(build['files']==131 and build['changed_date_only']==11 and build['general_urls']==99 and build['priority_urls']==33,'Build checks incomplete')
    require(browser['comparisons']==36 and browser['external_requests_forwarded']==0,'Browser checks incomplete')
    require(not browser['baseline_overflow'] and not browser['baseline_page_errors'],'Browser incidence')
    print('FINAL_RELEASE_VALIDATED',json.dumps({'sha':os.environ['FINAL_SHA'],'tree':os.environ['FINAL_TREE'],'date':DATE,'base':BASE,'protected':PROTECTED,'page_dates':9,'general_dates':9,'priority_dates':8,'general_urls':99,'priority_urls':33,'browser_comparisons':36,'main_or_pr_ref_updates':0,'deployments':0,'indexnow_notifications':0,'GA4_changes':0}),flush=True)
if __name__=='__main__': {'preflight':preflight,'objects':objects,'verify':verify,'seal':seal}[sys.argv[1]]()
