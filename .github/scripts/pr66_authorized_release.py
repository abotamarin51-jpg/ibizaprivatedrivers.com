"""Authorized PR66 date preparation. Only creates dangling Git objects, NEVER refs.
A separate read-only job verifies the exact resulting commit. Merge remains manual.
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
BRANCH='qa/2026-12-12-ipd-pr66-authorized-release'
PROTECTED={46:'fdd221a4bedc15c7b8c128bbb2664e38969f7116',57:'e0c9358c14f65d14dd28808c8483e3969321e9e1',60:'17389a9799dd2c12ec84ae49b464bcef0fabebc8',61:'d67fccc88ecdd1283dbce011c68df133d43488db',62:'ed45fb14dab4d1bd425920d660749be120355d4e',65:'46b2623b3683412bf7d25ae742d81d338b82bc11'}
ROOT=Path.cwd()
sys.path.insert(0,str(ROOT/'qa-control/.github/scripts/pr66-dates'))
import prepare_release_dates as dates
import pr66_dates_e2e as qa

def require(ok,message):
    if not ok: raise RuntimeError('STOP: '+message)

def git(root,*args,env=None):
    return subprocess.check_output(['git','-C',str(root),*args],env=env,stderr=subprocess.STDOUT,text=True).strip()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def api(path,data=None):
    require(not path.startswith('/') and '..' not in path,'Invalid API path')
    if data is not None: require(path in ('git/trees','git/commits'),'Unauthorized write endpoint')
    payload=None if data is None else json.dumps(data).encode()
    req=urllib.request.Request('https://api.github.com/repos/'+REPO+'/'+path,data=payload,
        headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','Content-Type':'application/json'},
        method='GET' if data is None else 'POST')
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=30) as r:
        require(r.status==(200 if data is None else 201),'Unexpected API status')
        return json.load(r)

def guards():
    require(os.environ.get('GITHUB_REPOSITORY')==REPO,'Wrong repository')
    require(os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH,'Wrong QA branch')
    require(os.environ.get('GITHUB_EVENT_NAME')=='push','Wrong trigger')
    require(os.environ.get('GITHUB_RUN_ATTEMPT')=='1','Do not retry an ambiguous release preparation')
    require(datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()==DATE,'Release date changed')
    require(api('branches/main')['commit']['sha']==BASE,'Production baseline moved')
    snapshot={}
    for number,sha in {**PROTECTED,66:HEAD}.items():
        p=api('pulls/'+str(number))
        require(p['state']=='open' and p['draft'] and not p['merged'] and p['head']['sha']==sha,'Protected PR changed: '+str(number))
        if number==66: require(p['base']['ref']=='main' and p['base']['sha']==BASE,'Unexpected PR66 base')
        snapshot[str(number)]=p['head']['sha']
    for number,sha in ((63,'cbb55583da20051ade3a517ad694ec9ad7a1c3aa'),(64,BASE)):
        p=api('pulls/'+str(number))
        require(p['merged'] and p['merge_commit_sha']==sha,'Published PR changed: '+str(number))
    print('PROTECTED_REFS_VERIFIED',json.dumps(snapshot),flush=True)

def exact_source():
    require(hashlib.sha256(Path(dates.__file__).read_bytes()).hexdigest()=='980ddcf2dacde65b90c2b00cb4efe45689d6bb40dab0c8803167233ffefe291a','Wrong date tool')
    require(dates.BASE==BASE and dates.HEAD==HEAD and qa.DATE==DATE,'Wrong pinned inputs')
    report=json.loads((ROOT/'qa-results/source.json').read_text())
    require(report['patch_sha256']=='92042cd447dcbdb6e1eb68e264cfa945604119e6f9fd04874db108cf0934f1cb','Date patch differs from proven rehearsal')
    require(git(ROOT/'candidate','rev-parse','HEAD')==HEAD,'Original PR66 moved')
    require(not git(ROOT/'candidate','status','--porcelain'),'Original PR66 checkout changed')
    expected=set(dates.PAGES)|set(dates.SITEMAPS)
    before,after=qa.hashes(ROOT/'candidate'),qa.hashes(ROOT/'dated-rehearsal')
    require(set(before)==set(after) and len(after)==140,'Unexpected source files')
    require({p for p in before if before[p]!=after[p]}==expected,'Unexpected date scope')
    for item in report['manifest']['files']:
        require(after[item['path']]==item['after_sha256'],'Manifest mismatch')
    return expected,after

def materialize():
    guards()
    expected,after=exact_source()
    candidate=ROOT/'candidate';dated=ROOT/'dated-rehearsal'
    env=dict(os.environ,GIT_DIR=str((candidate/'.git').resolve()),GIT_WORK_TREE=str(dated.resolve()),GIT_INDEX_FILE=str((ROOT/'isolated-release-index').resolve()))
    git(dated,'read-tree',HEAD,env=env)
    git(dated,'add','--',*sorted(expected),env=env)
    local_tree=git(dated,'write-tree',env=env)
    base_tree=git(candidate,'rev-parse',HEAD+'^{tree}')
    entries=[{'path':p,'mode':'100644','type':'blob','content':(dated/p).read_bytes().decode('utf-8')} for p in sorted(expected)]
    tree=api('git/trees',{'base_tree':base_tree,'tree':entries})
    require(tree['sha']==local_tree,'Remote tree differs from local validated content')
    commit=api('git/commits',{'message':'PR66 authorized final preparation: synchronize nine commercial page dates for 2026-12-12\n\nOwner approved reviewed copy and publication on 12 December 2026. Date-only follow-up: nine WebPage dateModified values, nine general and eight priority sitemap lastmod entries. Preserve 99/33 URLs, Analytics, selector, all other public content and protected drafts. No ref updated by preparation.','tree':local_tree,'parents':[HEAD]})
    require(commit['tree']['sha']==local_tree and [p['sha'] for p in commit['parents']]==[HEAD],'Unexpected final commit')
    sha=commit['sha'];require(re.fullmatch('[0-9a-f]{40}',sha),'Invalid final SHA')
    guards()
    with open(os.environ['GITHUB_OUTPUT'],'a') as f: f.write('sha='+sha+'\ntree='+local_tree+'\n')
    print('FINAL_CANDIDATE_CREATED',json.dumps({'sha':sha,'tree':local_tree,'parent':HEAD,'base':BASE,'date':DATE,'changed_files':sorted(expected),'source_files':140,'branch_updates':0,'deployments':0}),flush=True)

def verify():
    guards()
    expected,after=exact_source()
    root=ROOT/'final-candidate';sha=os.environ['FINAL_SHA'];tree=os.environ['FINAL_TREE']
    require(re.fullmatch('[0-9a-f]{40}',sha) is not None,'Bad final SHA')
    require(git(root,'rev-parse','HEAD')==sha and git(root,'rev-parse','HEAD^{tree}')==tree,'Wrong final checkout')
    require(git(root,'show','-s','--format=%P','HEAD')==HEAD,'Wrong final parent')
    require(qa.hashes(root)==after,'Exact final commit differs from reconstructed date patch')
    require(set(git(root,'diff','--name-only',BASE,sha).splitlines())==expected,'Final vs production scope changed')
    require(not git(root,'status','--porcelain'),'Dirty final checkout')
    for path in ('analytics.js','robots.txt','llms.txt','llms-full.txt','privacy/index.html','contact/index.html'):
        require(git(root,'rev-parse',BASE+':'+path)==git(root,'rev-parse',sha+':'+path),'Protected public file changed: '+path)
    print('EXACT_FINAL_COMMIT_VERIFIED',json.dumps({'sha':sha,'tree':tree,'files':140,'changed_vs_production':11,'unchanged_vs_production':129,'general_urls':99,'priority_urls':33,'date':DATE,'protected_refs_unchanged':True}),flush=True)

if __name__=='__main__': {'materialize':materialize,'verify':verify,'guards':guards}[sys.argv[1]]()
