"""Deterministic local-only candidates. Never writes the checked-out source or Git refs."""
import argparse, hashlib, json, re, shutil, subprocess
from pathlib import Path
BASE='accb7ce9415d4a1c85b2f62892262bf302689cc5'
P57='e0c9358c14f65d14dd28808c8483e3969321e9e1'
B57='b3ac421a6fe62cd06c162b0ea4e2ef924d52a31d'
P60='17389a9799dd2c12ec84ae49b464bcef0fabebc8'
PATHS=['ar/private-chauffeur-ibiza/index.html','chauffeur-service/index.html','conductor-privado-ibiza.md','de/privatchauffeur-ibiza/index.html','fr/chauffeur-prive-ibiza/index.html','mercedes-v-class-ibiza/index.html','multi-day-chauffeur-ibiza/index.html','villa-transfers/index.html','yacht-transfers/index.html']
def git(root,*args): return subprocess.check_output(['git','-C',str(root),*args])
def exact(s,old,new):
    assert s.count(old)==1, 'Expected one source marker: '+old[:100]
    return s.replace(old,new)
def show(root,ref,path): return git(root,'show',ref+':'+path).decode('utf-8')
def hashes(root): return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and '.git' not in p.parts}
def prepare(root,out,mode):
    assert root.resolve()!=out.resolve() and not out.exists()
    assert git(root,'rev-parse','HEAD').decode().strip()==BASE
    shutil.copytree(root,out,ignore=shutil.ignore_patterns('.git'))
    before=hashes(out)
    if mode=='commercial':
        for path in PATHS:
            old,draft=show(root,B57,path),show(root,P57,path)
            live=(root/path).read_text(encoding='utf-8')
            if live!=old:
                assert path=='multi-day-chauffeur-ibiza/index.html', 'Unexpected integration conflict: '+path
                assert exact(old,'"dateModified":"2026-09-01"','"dateModified":"2026-12-11"')==live
                draft=exact(draft,'"dateModified":"2026-09-01"','"dateModified":"2026-12-11"')
            (out/path).write_text(draft,encoding='utf-8')
        after=hashes(out)
        assert set(after)==set(before)
        assert {p for p in before if before[p]!=after[p]}==set(PATHS)
        print('PASS commercial: nine exact PR57 changes; sole date conflict resolved; published PR63 date retained')
    else:
        bootstrap=Path(__file__).with_name('bootstrap.js').read_text(encoding='utf-8')
        (out/'assets/ipd-analytics-bootstrap.js').write_text(bootstrap,encoding='utf-8')
        pattern=re.compile(r'<!-- GOOGLE ANALYTICS \+ CONSENT MODE -->\s*<script>\s*window\.dataLayer[\s\S]*?</script>\s*<script async src="https://www\.googletagmanager\.com/gtag/js\?id=G-BB9SWKE384"></script>')
        updated=[]
        for f in out.rglob('*.html'):
            if '.github' in f.parts: continue
            source=f.read_text(encoding='utf-8')
            if 'www.googletagmanager.com/gtag/js' not in source: continue
            new,n=pattern.subn('<script src="/assets/ipd-analytics-bootstrap.js"></script>',source)
            assert n==1 and 'www.googletagmanager.com/gtag/js' not in new, 'Unrecognised bootstrap: '+str(f)
            f.write_text(new,encoding='utf-8');updated.append(str(f.relative_to(out)))
        assert len(updated)>=90, 'Incomplete global bootstrap inventory'
        analytics=show(root,P60,'analytics.js')
        start=analytics.index('  function updateConsent(choice) {')
        end=analytics.index('  function copyForLanguage()',start)
        analytics=analytics[:start]+'''  function updateConsent(choice) {
    if (window.ipdAnalytics) window.ipdAnalytics.setConsent(choice);
  }

'''+analytics[end:]
        manual="      if (choice === 'granted' && typeof window.gtag === 'function') {\n        window.gtag('event', 'page_view', {page_location: window.location.href,page_title: document.title});\n      }\n"
        analytics=exact(analytics,manual,'      // The early bootstrap owns the one manual page_view per document.\n')
        analytics=exact(analytics,'      page_location: window.location.origin + window.location.pathname,',"      page_location: window.ipdAnalytics ? window.ipdAnalytics.context().page_location : window.location.origin + '/',\n      page_referrer: window.ipdAnalytics ? window.ipdAnalytics.context().page_referrer : '',")
        (out/'analytics.js').write_text(analytics,encoding='utf-8')
        print('Bootstrap inventory:',json.dumps(sorted(updated)))
        print('PASS privacy prototype: early opt-in bootstrap, PR60 contact changes and one explicit page-view owner')
        print('RELEASE GATE: materialised candidate only; GA4 Enhanced Measurement/network/attribution settings remain unverified')
    after=hashes(out)
    for f in ['sitemap.xml','sitemap-priority.xml','robots.txt','llms.txt','llms-full.txt']:
        assert (root/f).read_bytes()==(out/f).read_bytes(),f
    changes={p:after[p] for p in after if before.get(p)!=after[p]}
    print('CANDIDATE_MANIFEST',json.dumps(changes,sort_keys=True))
    return changes
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['commercial','privacy']);p.add_argument('root',type=Path);p.add_argument('output',type=Path);a=p.parse_args();prepare(a.root,a.output,a.mode)
