"""Pure offline tests for selection and snapshot contract, no Oracle required."""
import sys,types,unittest,json,importlib.util
from pathlib import Path
from unittest.mock import Mock

class RuleError(Exception): pass
class ValidationError(RuleError): pass
class BusinessRuleError(RuleError): pass
mod=types.ModuleType('core.exceptions');mod.BusinessRuleError=BusinessRuleError;mod.ValidationError=ValidationError
sys.modules.setdefault('core',types.ModuleType('core'));sys.modules['core.exceptions']=mod
spec=importlib.util.spec_from_file_location('pool',Path(__file__).parents[1]/'question_pool.py')
pool=importlib.util.module_from_spec(spec);spec.loader.exec_module(pool)

def rows(n=100):
    out=[]
    for qid in range(1,n+1):
        for opt in range(1,5):
            out.append({'question_id':qid,'question_type':'MCQ_SINGLE','question_marks':1,
                        'option_id':qid*10+opt,'is_correct':'Y' if opt==2 else 'N'})
    return out

class QuestionPoolTests(unittest.TestCase):
    def test_100_draw_10_without_replacement_and_restored(self):
        chosen=pool.select_question_ids(rows(),10)
        self.assertEqual(len(chosen),10)
        self.assertEqual(len(set(chosen)),10)
        self.assertTrue(all(1<=v<=100 for v in chosen))
        snap=json.dumps({'version':1,'questions':{},'selected_question_ids':chosen})
        self.assertEqual(pool.read_selected_question_ids(snap,True),frozenset(chosen))
    def test_selection_source_only_and_seed_control(self):
        sel=pool.select_question_ids(rows(12),3,lambda ids,k:list(reversed(ids))[:k])
        self.assertEqual(sel,[10,11,12])
        with self.assertRaises(BusinessRuleError):pool.select_question_ids(rows(4),3,lambda ids,k:[9,9,9])
    def test_missing_snapshot_fails_closed(self):
        for value in (None,'','{}','{"selected_question_ids":[]}', '{"selected_question_ids":[1,1]}','{"selected_question_ids":[true]}'):
            with self.subTest(value=value),self.assertRaises(BusinessRuleError):pool.read_selected_question_ids(value,True)
    def test_insufficient_or_invalid_question_pool(self):
        with self.assertRaises(BusinessRuleError):pool.select_question_ids(rows(3),4)
        mixed=rows(3);mixed[0]['question_type']='CODING'
        with self.assertRaises(BusinessRuleError):pool.select_question_ids(mixed,2)
        mixed=rows(3);mixed[1]['is_correct']='N'
        with self.assertRaises(BusinessRuleError):pool.select_question_ids(mixed,2)
        mixed=rows(3);mixed[4]['question_marks']=2
        with self.assertRaises(BusinessRuleError):pool.select_question_ids(mixed,2)
    def test_instructor_configurable_large_pool_and_large_draw(self):
        selected=pool.select_question_ids(rows(200),125)
        self.assertEqual(len(selected),125)
        self.assertEqual(len(set(selected)),125)
        self.assertEqual(pool.read_selected_question_ids(json.dumps({'selected_question_ids':selected}),True),frozenset(selected))
        with self.assertRaises(BusinessRuleError):pool.select_question_ids(rows(501),15)

    def test_bad_config_rejected(self):
        for x in (0,501,-1,3.5,'2.0','abc',True,[],{}):
            with self.subTest(x=x),self.assertRaises(ValidationError):pool.validate_draw_count(x)
        self.assertEqual(pool.validate_draw_count('10'),10)
        self.assertEqual(pool.validate_draw_count('101'),101)
        self.assertEqual(pool.validate_draw_count(500),500)
        self.assertIsNone(pool.validate_draw_count(None))

if __name__=='__main__':unittest.main()
