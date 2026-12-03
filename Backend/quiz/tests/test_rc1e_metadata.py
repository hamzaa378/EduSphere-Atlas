import json
import unittest
from unittest.mock import patch
import sys,types,importlib.util
# Test the actual repository projection without a native ODBC driver or Django settings.
from pathlib import Path
from unittest.mock import Mock
query=types.ModuleType('database.query');query.fetch_all=Mock();query.fetch_one=Mock();query.execute=Mock()
schema=types.ModuleType('database.schema');schema.object_name=lambda name:name
with patch.dict(sys.modules,{'database':types.ModuleType('database'),'database.query':query,'database.schema':schema}):
    spec=importlib.util.spec_from_file_location('rc1e_repository_fixture',Path(__file__).resolve().parents[1]/'repository.py')
    repo=importlib.util.module_from_spec(spec);spec.loader.exec_module(repo)

class StructuredMetadata(unittest.TestCase):
    def data(self,config):
        with patch.object(repo,'fetch_all',return_value=[{'question_id':7,'coding_config':json.dumps(config)}]):
            return repo.get_student_coding_metadata([7])[7]
    def config(self):
        return {'assessment_mode':'python_function','function_signature':{'name':'solve','parameters':['n']},'languages':['python'],'tests':[{'input':'[1]','expected_output':'2','hidden':False},{'input':'[999]','expected_output':'"PRIVATE"','hidden':True}]}
    def test_public_projection(self):
        data=self.data(self.config());self.assertEqual(data['function_signature'],{'name':'solve','parameters':['n']});self.assertEqual(len(data['sample_tests']),1);self.assertNotIn('PRIVATE',json.dumps(data));self.assertNotIn('999',json.dumps(data));self.assertNotIn('weight',data['sample_tests'][0])
    def test_malformed_signature_fails_closed(self):
        data=self.config();data['function_signature']['parameters']=['n',{'private':'SECRET'}];self.assertEqual(self.data(data),{'languages':[],'sample_tests':[]})
    def test_invalid_mode_fails_closed(self):
        data=self.config();data['assessment_mode']='unexpected';self.assertEqual(self.data(data),{'languages':[],'sample_tests':[]})
    def test_invalid_visibility_fails_closed(self):
        data=self.config();data['tests'][1]['hidden']=0;self.assertEqual(self.data(data),{'languages':[],'sample_tests':[]})
    def test_console_public_still_supported(self):
        data={'languages':['python'],'tests':[{'input':'1','expected_output':'2','hidden':False}]};self.assertEqual(self.data(data),{'languages':['python'],'sample_tests':[{'input':'1','expected_output':'2'}]})

    def test_ruby_projection_never_exposes_hidden_keys(self):
        c=self.config();c['assessment_mode']='ruby_function';c['languages']=['ruby'];data=self.data(c)
        self.assertEqual(data['languages'],['ruby']);self.assertEqual(data['assessment_mode'],'ruby_function');self.assertEqual(data['function_signature']['name'],'solve');self.assertNotIn('PRIVATE',json.dumps(data))
