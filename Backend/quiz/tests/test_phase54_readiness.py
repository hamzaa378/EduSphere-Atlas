import ast, unittest
from pathlib import Path
from quiz.assessment_readiness import evaluate


def q(qid, kind='MCQ_SINGLE', marks='2.00', flags=('Y','N'), **extra):
    return [dict(question_id=qid,question_type=kind,question_marks=marks,question_order=qid,
                 option_id=qid*100+i,is_correct=f,option_order=i+1,**extra) for i,f in enumerate(flags)] or [dict(question_id=qid,question_type=kind,question_marks=marks,question_order=qid,option_id=None)]

class AuditTests(unittest.TestCase):
    def report(self, rows, **kw):
        return evaluate(rows, **{'official':False,'attempts_started':False,**kw})
    def test_mixed_quiz_bad_mcq(self):
        r=self.report(q(1,flags=('Y','Y'))+q(2,'CODING',flags=()))
        self.assertTrue(r['question_findings'][0]['issues']);self.assertTrue(r['question_findings'][1]['configuration_review_required'])
    def test_good_mixed_quiz(self):
        r=self.report(q(1)+q(2,'LONG_TEXT',flags=()));self.assertFalse(r['issues']);self.assertEqual(r['type_counts'],{'LONG_TEXT':1,'MCQ_SINGLE':1})
    def test_true_false_wrong_count(self): self.assertTrue(self.report(q(1,'TRUE_FALSE',flags=('Y','N','N')))['issues'])
    def test_multi_no_answer(self): self.assertTrue(self.report(q(1,'MCQ_MULTI',flags=('N','N')))['issues'])
    def test_multi_valid(self): self.assertFalse(self.report(q(1,'MCQ_MULTI',flags=('Y','Y','N')))['issues'])
    def test_invalid_flag(self): self.assertTrue(self.report(q(1,flags=('Y','?')))['issues'])
    def test_ordering_duplicate(self):
        rows=q(1,'ORDERING');rows[1]['option_order']=1;self.assertTrue(self.report(rows)['issues'])
    def test_ordering_valid(self): self.assertFalse(self.report(q(1,'ORDERING'))['issues'])
    def test_matching(self):
        rows=q(1,'MATCHING');rows[0].update(match_side='L',match_key='key');rows[1].update(match_side='R',match_key='key');self.assertFalse(self.report(rows)['issues']);rows[1]['match_key']='other';self.assertTrue(self.report(rows)['issues'])
    def test_unequal_draw_range(self):
        r=self.report(q(1,marks='1')+q(2,marks='3')+q(3,marks='5'),draw_count=2);self.assertEqual((r['form_min_marks'],r['form_max_marks']),('4','8'));self.assertEqual(r['total_marks'],'9')
    def test_full_pool(self):
        r=self.report(q(1)+q(2,marks='3.00'));self.assertEqual((r['form_min_marks'],r['form_max_marks']),('5.00','5.00'));self.assertEqual(r['form_question_count'],2)
    def test_bad_draw(self):
        for draw in (0,2,True,'1.5','NaN'):
            r=self.report(q(1),draw_count=draw);self.assertIsNone(r['form_max_marks']);self.assertTrue(r['issues'])
    def test_equivalent_decimal_marks(self): self.assertTrue(self.report(q(1,marks='2')+q(2,marks='2.00'))['equal_question_marks'])
    def test_component_match(self): self.assertEqual(self.report(q(1)+q(2),official=True,draw_count=1,component_max=2)['component_comparison'],'MATCH')
    def test_component_difference(self): self.assertEqual(self.report(q(1),official=True,component_max=3)['component_comparison'],'DIFFERENT')
    def test_component_invalid(self): self.assertEqual(self.report(q(1),official=True,component_max='NaN')['component_comparison'],'UNKNOWN')
    def test_mark_mismatch(self):
        rows=q(1);rows[1]['question_marks']='3';self.assertIsNone(self.report(rows)['total_marks'])
    def test_no_secrets(self):
        rows=q(1);rows[0].update(option_text='SECRET_OPTION',question_text='SECRET_QUESTION',coding_config='SECRET_TEST');r=self.report(rows);self.assertNotIn('SECRET',str(r));self.assertNotIn('is_correct',str(r));self.assertNotIn('option_id',str(r))
    def test_scope_and_wiring(self):
        root=Path(__file__).resolve().parents[1];tree=ast.parse((root/'services.py').read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='QuizService');m=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='assessment_readiness');s=ast.unparse(m);self.assertLess(s.index('instructor_owns_offering'),s.index('get_quiz_content_rows'));self.assertIn('component_max=',s);self.assertIn('draw_count=',s)
        view=(root/'views.py').read_text();self.assertIn('class QuizAssessmentReadinessView(NoStoreQuizAPIView)',view)
if __name__=='__main__':unittest.main()
