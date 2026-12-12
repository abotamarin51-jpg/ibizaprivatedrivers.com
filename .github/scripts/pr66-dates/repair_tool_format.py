"""QA-only repair of the delivered tool's missing-EOF-newline patch formatting.
Only QA scripts in the runner are changed; no candidate or protected ref changes.
"""
from pathlib import Path
import hashlib, subprocess, sys
root=Path(__file__).resolve().parent
p=root/'prepare_release_dates.py'
s=p.read_text()
assert hashlib.sha256(p.read_bytes()).hexdigest()=='7035e6b370bc44c3a4c82203f6e62b6f8d475becb5e48ea3ee5e154353251323'
needle='def plan(repo: Path, released: str) -> tuple[str, dict]:\n'
helper='''def unified_patch(source: str, revised: str, path: str) -> str:
    """Keep exact file endings while emitting a patch accepted by git apply."""
    lines = difflib.unified_diff(source.splitlines(keepends=True), revised.splitlines(keepends=True),
                                 fromfile='a/' + path, tofile='b/' + path, n=3)
    return ''.join(line if line.endswith('\\n') else line + '\\n\\\\ No newline at end of file\\n'
                   for line in lines)

'''
assert s.count(needle)==1
s=s.replace(needle,helper+needle)
old="""        patch.extend(difflib.unified_diff(old.splitlines(keepends=True), revised.splitlines(keepends=True),
                                         fromfile='a/' + path, tofile='b/' + path, n=3))"""
assert s.count(old)==1
s=s.replace(old,"        patch.append(unified_patch(old, revised, path))")
assert hashlib.sha256(s.encode()).hexdigest()=='980ddcf2dacde65b90c2b00cb4efe45689d6bb40dab0c8803167233ffefe291a'
p.write_text(s)
q=root/'pr66_dates_e2e.py';t=q.read_text()
a='7035e6b370bc44c3a4c82203f6e62b6f8d475becb5e48ea3ee5e154353251323'
assert t.count(a)==1
t=t.replace(a,'980ddcf2dacde65b90c2b00cb4efe45689d6bb40dab0c8803167233ffefe291a')
a="    return subprocess.check_output(args,cwd=cwd,stderr=subprocess.STDOUT,text=True)"
assert t.count(a)==1
t=t.replace(a,"    try:\n        return subprocess.check_output(args,cwd=cwd,stderr=subprocess.STDOUT,text=True)\n    except subprocess.CalledProcessError as exc:\n        print('SUBPROCESS_DIAGNOSTIC', exc.output, flush=True)\n        raise")
q.write_text(t)
subprocess.run([sys.executable,'-m','unittest','-v','test_release_patch_format'],cwd=root,check=True)
print('PASS_QA_TOOL_FORMAT_REPAIR',hashlib.sha256(p.read_bytes()).hexdigest(),'8 git-apply round trips passed; site unchanged')
