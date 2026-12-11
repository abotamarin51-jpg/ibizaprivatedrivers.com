"""Supplemental QA. No live IndexNow submission; optional GitHub history is GET only."""
import os, json, tempfile, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path.cwd()/".github/scripts"))
import indexnow as m
assert Path(m.__file__).resolve() == (Path.cwd()/".github/scripts/indexnow.py").resolve(), "Wrong IndexNow candidate module"

def main():
    repo = "owner/repo"
    sha = "a"*40
    url = m.ORIGIN+"/"
    own = dict(id=12,workflow_id=m.NOTIFY_WORKFLOW,path=m.NOTIFY_PATH,
               event="workflow_run",head_branch="main",head_sha=sha,
               repository={"full_name":repo},head_repository={"full_name":repo},
               run_attempt=1,status="in_progress")
    trigger = dict(conclusion="success",head_branch="main",workflow_id=m.PAGES_WORKFLOW,
                   head_repository={"full_name":repo},head_sha=sha,id=42)
    prior = dict(trigger,id=41,head_sha="b"*40,run_number=41)
    trigger["run_number"]=42
    xml = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'+url+'</loc></url></urlset>').encode()
    html = ('<html><head><link rel="canonical" href="'+url+'"></head></html>').encode()
    def fakegit(*args):
        if args[:2]==("rev-parse","HEAD"): return sha.encode()
        if args[0]=="show": return xml
        if args[0]=="diff": return b"index.html\0"
        raise AssertionError(args)
    def fakeget(u):
        if u==m.ORIGIN+"/"+m.KEY_FILE: return (200,m.KEY.encode(),{})
        if u==m.ORIGIN+"/sitemap.xml": return (200,xml,{})
        if u==url: return (200,html,{"Content-Type":"text/html"})
        raise AssertionError(u)
    for duplicate in (False,True):
        history_calls=[]
        def fakeapi(path):
            if "/actions/runs?" in path:
                history_calls.append(path)
                rows=[own]
                if duplicate and len(history_calls)>1:
                    rows.append(dict(own,id=13,status="queued"))
                return dict(total_count=len(rows),workflow_runs=rows)
            if "/actions/workflows/" in path: return {"workflow_runs":[trigger,prior]}
            raise AssertionError(path)
        with tempfile.TemporaryDirectory() as td:
            event=Path(td)/"event.json"
            event.write_text(json.dumps({"workflow_run":trigger}))
            env=dict(GITHUB_EVENT_NAME="workflow_run",GITHUB_EVENT_PATH=str(event),GITHUB_REPOSITORY=repo,GITHUB_RUN_ID="12",GITHUB_RUN_ATTEMPT="1")
            with patch.dict(os.environ,env),patch.object(m,"git",side_effect=fakegit),patch.object(m,"api",side_effect=fakeapi),patch.object(m,"check_local",return_value={url}),patch.object(m,"get",side_effect=fakeget),patch.object(m,"submit") as submit,patch.object(m.urllib.request,"build_opener",side_effect=AssertionError("network forbidden")):
                m.notify()
                assert len(history_calls)==2
                if duplicate: submit.assert_not_called()
                else: submit.assert_called_once_with([url])
        print("PASS mocked full notification flow: duplicate before POST blocked" if duplicate else "PASS unique first attempt reaches mocked submit exactly once")
    print("PASS no real notification or network request in integration tests")

def history():
    repo="abotamarin51-jpg/ibizaprivatedrivers.com"
    sha="cbb55583da20051ade3a517ad694ec9ad7a1c3aa"
    # Exact same GET endpoint used by the proposed guard; no external API or submission.
    h=m.api("repos/"+repo+"/actions/runs?head_sha="+sha+"&event=workflow_run&branch=main&per_page=100")
    assert h["total_count"]==len(h["workflow_runs"]) and 0<h["total_count"]<=100
    rows=[r for r in h["workflow_runs"] if r.get("workflow_id")==m.NOTIFY_WORKFLOW]
    actual=[r for r in rows if r["id"]==48744375245]
    assert len(actual)==1
    r=actual[0]
    assert r["conclusion"]=="success" and r["status"]=="completed"
    assert r["path"]==m.NOTIFY_PATH and r["head_sha"]==sha and r["head_branch"]=="main" and r["event"]=="workflow_run"
    assert r["repository"]["full_name"]==repo and r["head_repository"]["full_name"]==repo
    synthetic=dict(r,id=999999999999,run_attempt=1,status="in_progress",conclusion=None)
    combined={"total_count":h["total_count"]+1,"workflow_runs":h["workflow_runs"]+[synthetic]}
    assert not m.notification_permitted(combined,synthetic["id"],1,sha,repo)
    print("PASS real read-only GitHub history schema; historical PR63 successful run blocks synthetic repeat")
if __name__=="__main__":
    history() if len(sys.argv)>1 and sys.argv[1]=="history" else main()
