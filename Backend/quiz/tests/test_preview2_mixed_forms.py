import unittest
from collections import Counter
from quiz.official_forms import official_pool_report,select_official_question_ids,_quotas
from core.exceptions import BusinessRuleError
from quiz.question_pool import select_question_ids

def rows():
    result=[]
    for i,kind in enumerate(['MCQ_SINGLE']*5+['MCQ_MULTI']*3+['TRUE_FALSE']*2,1):
        flags=['Y','N'] if kind!='MCQ_MULTI' else ['Y','Y','N']
        for j,flag in enumerate(flags,1):
            result.append(dict(question_id=i,question_type=kind,question_marks='2.00',option_id=i*10+j,is_correct=flag))
    return result
class Mixed(unittest.TestCase):
    def test_report(self):
        r=official_pool_report(rows(),6,12);self.assertTrue(r['eligible']);self.assertEqual(sum(r['type_draw_counts'].values()),6);self.assertEqual(r['type_draw_counts'],{'MCQ_MULTI':2,'MCQ_SINGLE':3,'TRUE_FALSE':1});self.assertNotIn('option_id',str(r))
    def test_constant_type_mix(self):
        source=rows();kinds={r['question_id']:r['question_type'] for r in source};expected=official_pool_report(source,6,12)['type_draw_counts']
        for _ in range(30):
            picked=select_official_question_ids(source,6,12);self.assertEqual(Counter(kinds[i] for i in picked),expected);self.assertEqual(len(set(picked)),6)
    def test_impossible_mix(self):self.assertFalse(official_pool_report(rows(),2,4)['eligible'])
    def test_wrong_marks(self):self.assertFalse(official_pool_report(rows(),6,13)['eligible'])
    def test_invalid_option(self):
        r=rows();r[0]['is_correct']='?';self.assertFalse(official_pool_report(r,6,12)['eligible'])
    def test_duplicate_option(self):
        r=rows();r.append(r[0]);self.assertFalse(official_pool_report(r,6,12)['eligible'])
    def test_inconsistent_marks(self):
        r=rows();r[0]['question_marks']=3;self.assertFalse(official_pool_report(r,6,12)['eligible'])
    def test_invalid_type(self):
        r=rows();r[0]['question_type']='LONG_TEXT';self.assertFalse(official_pool_report(r,6,12)['eligible'])
    def test_invalid_id(self):
        r=rows();r[0]['question_id']=1.5;self.assertFalse(official_pool_report(r,6,12)['eligible'])
    def test_sampler_rejected(self):
        with self.assertRaises(BusinessRuleError):select_official_question_ids(rows(),6,12,lambda ids,k:[999]*k)
    def test_practice_unchanged(self):
        with self.assertRaises(BusinessRuleError):select_question_ids(rows(),6)
    def test_quota_all_capacities(self):
        for a in range(1,8):
            for b in range(1,8):
                for c in range(1,8):
                    g={'A':list(range(a)),'B':list(range(b)),'C':list(range(c))}
                    for count in range(3,a+b+c+1):
                        q=_quotas(g,count);self.assertEqual(sum(q.values()),count);self.assertTrue(all(1<=q[k]<=len(g[k]) for k in g))
