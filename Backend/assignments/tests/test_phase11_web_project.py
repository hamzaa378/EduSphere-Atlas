"""Backend accepts only tight manual web-project envelopes, no ORM required."""
import sys,types,unittest,json,importlib.util
from pathlib import Path
class ValidationError(Exception):pass
exc=types.ModuleType('core.exceptions');exc.ValidationError=ValidationError
sys.modules.setdefault('core',types.ModuleType('core'));sys.modules['core.exceptions']=exc
spec=importlib.util.spec_from_file_location('web',Path(__file__).parents[1]/'web_project.py')
web=importlib.util.module_from_spec(spec);spec.loader.exec_module(web)
class WebTests(unittest.TestCase):
 def test_good_project(self):
  data={'html':'<h1>Test</h1>','css':'h1{color:red}','js':'console.log(1)'}
  self.assertEqual(web.parse_web_project(web.MARKER+json.dumps(data)),data)
 def test_bad_project(self):
  for bad in ('',"<script>alert(1)</script>",web.MARKER+'{}',web.MARKER+'{"html":42,"css":"","js":""}',web.MARKER+'{"html":"","css":"","js":""}',web.MARKER+json.dumps({'html':'A'*40000,'css':'','js':''})):
   with self.subTest(bad=bad[:20]),self.assertRaises(ValidationError):web.parse_web_project(bad)
if __name__=='__main__':unittest.main()
