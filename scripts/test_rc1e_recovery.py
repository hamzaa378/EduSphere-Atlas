import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from resume_rc1_native import verify

class Recovery(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        self.project=root/'project';self.project.mkdir();self.evidence=root/'evidence';self.evidence.mkdir();self.archive=root/'source.zip'
        data=b'example source';self.source=self.project/'README.md';self.source.write_bytes(data)
        manifest=(hashlib.sha256(data).hexdigest()+'  README.md\n').encode();(self.project/'SOURCE_SHA256.txt').write_bytes(manifest)
        with zipfile.ZipFile(self.archive,'w') as z:z.writestr('EduSphere-Atlas/README.md',data);z.writestr('EduSphere-Atlas/SOURCE_SHA256.txt',manifest)
        self.digest=hashlib.sha256(self.archive.read_bytes()).hexdigest();dist=self.project/'Frontend'/'dist';dist.mkdir(parents=True);self.asset=dist/'index.html';self.asset.write_bytes(b'html')
        self.inventory=self.evidence/'04_dist_inventory.json';self.inventory.write_text(json.dumps([{'path':'index.html','bytes':4,'sha256':hashlib.sha256(b'html').hexdigest()}]),encoding='utf-8-sig')
        logs={'00_source.log':'PASS: ZIP SHA256; 1 source hashes','03_installer_structure.log':'Ran 6 tests','03_backend.log':'Backend executions: 3 failed groups: []','03_vue.log':'PASS: 2 Vue SFCs','04_vite_build.log':'built in','05_django_check.log':'System check identified no issues','05_oracle_app_readonly.log':'PASS: PHASE50_APP_ACCOUNT_READ_ONLY','05_judge_configuration.log':'PASS: all three verified profiles configured','03_frontend.log':'# tests 4\n# pass 4\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n'}
        for name,value in logs.items():(self.evidence/name).write_text(value,encoding='utf-16')
    def check(self):return verify(self.archive,self.digest,self.project,self.evidence,1,3,4,2)
    def test_valid_utf16_logs_bom_inventory(self):self.assertEqual(self.check()['production_files'],1)
    def test_source_modified(self):
        self.source.write_bytes(b'changed');self.assertRaises(ValueError,self.check)
    def test_asset_modified(self):
        self.asset.write_bytes(b'fail');self.assertRaises(ValueError,self.check)
    def test_extra_asset(self):
        self.asset.with_name('extra').write_bytes(b'x');self.assertRaises(ValueError,self.check)
    def test_duplicate_tap_summary(self):
        path=self.evidence/'03_frontend.log';path.write_text(path.read_text(encoding='utf-16')+'# pass 4\n',encoding='utf-16');self.assertRaises(ValueError,self.check)
    def test_unsafe_asset_path(self):
        data=json.loads(self.inventory.read_text(encoding='utf-8-sig'));data[0]['path']='../index.html';self.inventory.write_text(json.dumps(data));self.assertRaises(ValueError,self.check)
    def test_duplicate_assets(self):
        data=json.loads(self.inventory.read_text(encoding='utf-8-sig'));self.inventory.write_text(json.dumps(data+data));self.assertRaises(ValueError,self.check)
    def test_wrong_archive_hash(self):
        self.digest='0'*64;self.assertRaises(ValueError,self.check)
if __name__=='__main__':unittest.main()
