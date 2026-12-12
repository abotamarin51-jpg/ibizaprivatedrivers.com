"""Git round-trip regression cases for exact file endings; no network."""
import tempfile,subprocess,unittest
from pathlib import Path
import prepare_release_dates as m
class PatchFormatTests(unittest.TestCase):
    def roundtrip(self,pairs):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); patch=''
            for i,(before,after) in enumerate(pairs):
                name=f'page-{i}.html'; (root/name).write_bytes(before.encode())
                patch+=m.unified_patch(before,after,name)
            path=root/'review.patch';path.write_bytes(patch.encode())
            def apply(*options):
                r=subprocess.run(['git','-C',td,'apply',*options,str(path)],capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
            apply('--check');apply()
            for i,(_,after) in enumerate(pairs):self.assertEqual((root/f'page-{i}.html').read_bytes(),after.encode())
            apply('--reverse','--check');apply('--reverse')
            for i,(before,_) in enumerate(pairs):self.assertEqual((root/f'page-{i}.html').read_bytes(),before.encode())
    def test_changed_last_line_without_newline(self):self.roundtrip([('old','new')])
    def test_changed_last_line_with_newline(self):self.roundtrip([('old\n','new\n')])
    def test_context_last_line_without_newline(self):self.roundtrip([('old\nunchanged','new\nunchanged')])
    def test_add_final_newline(self):self.roundtrip([('old','new\n')])
    def test_remove_final_newline(self):self.roundtrip([('old\n','new')])
    def test_multiple_files_without_final_newline(self):self.roundtrip([('one\nold','one\nnew'),('old\ntwo','new\ntwo')])
    def test_unicode_minified_without_final_newline(self):self.roundtrip([('<p>السائق · Chófer · €</p><s>old</s>','<p>السائق · Chófer · €</p><s>new</s>')])
    def test_crlf_file(self):self.roundtrip([('one\r\nold\r\nend','one\r\nnew\r\nend')])
if __name__=='__main__':unittest.main(verbosity=2)
