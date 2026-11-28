"""Phase 9: fail-closed, persistent variants across choice question types."""
import json
import unittest
from decimal import Decimal
from core.exceptions import BusinessRuleError, ValidationError
from quiz.variants import (validate_choice_variant_config, build_choice_variant,
                           parse_snapshot, apply_grading_snapshot)
from test_phase8_mcq_versions import _score_question

TEMPLATE='Is {{a}} {{op}} {{b}} equal to {{c}}?'
ARITH='Calculate {{a}} {{op}} {{b}}.'
BASE={'a_min':1,'a_max':5,'b_min':2,'b_max':7,'operation':'ADD'}


class GeneralizedChoiceTests(unittest.TestCase):
    def test_true_false_both_truths_and_stable_keys(self):
        options=[{'option_id':25,'option_text':'False'}, {'option_id':26,'option_text':'True'}]
        config={'kind':'ARITHMETIC_TRUE_FALSE',**BASE,'false_offset':3}
        validate_choice_variant_config(config,TEMPLATE,options,question_type='TRUE_FALSE')
        truth=build_choice_variant(config,TEMPLATE,options,question_type='TRUE_FALSE',chooser=lambda n:1 if n==2 else 0)
        false=build_choice_variant(config,TEMPLATE,options,question_type='TRUE_FALSE',chooser=lambda n:0)
        self.assertEqual(truth['correct_option_id'],26)
        self.assertEqual(false['correct_option_id'],25)
        self.assertIn('equal to 3?',truth['question_text'])
        self.assertIn('equal to 6?',false['question_text'])
        self.assertNotIn('{{c}}',truth['question_text'])
        self.assertEqual(set(truth['option_texts']),{'25','26'})
        for snapshot,answer in ((truth,26),(false,25)):
            q={'question_id':7,'question_type':'TRUE_FALSE','variant_config':json.dumps(config),
               'question_text':TEMPLATE,'question_marks':5,
               'options':[{'option_id':i,'option_text':str(i),'is_correct':'Y' if i!=answer else 'N'} for i in (25,26)]}
            report=apply_grading_snapshot([q],{'7':snapshot})[0]
            self.assertEqual(_score_question(report,{'response_text':''},[answer],[],[])[:2],(Decimal(5),True))
            self.assertEqual(_score_question(report,{'response_text':''},[25 if answer==26 else 26],[],[])[:2],(Decimal(0),False))
            self.assertEqual(parse_snapshot(json.dumps({'version':1,'questions':{'7':snapshot}}))['7']['correct_option_id'],answer)

    def test_true_false_validation_does_not_guess_option_ids(self):
        config={'kind':'ARITHMETIC_TRUE_FALSE',**BASE,'false_offset':1}
        for options in ([1,2], [{'option_id':5,'option_text':'Yes'},{'option_id':6,'option_text':'No'}],
                        [{'option_id':5,'option_text':'True'},{'option_id':6,'option_text':'TRUE'}]):
            with self.subTest(options=options),self.assertRaises(ValidationError):
                validate_choice_variant_config(config,TEMPLATE,options,question_type='TRUE_FALSE')
        for delta in (0,True,1001,'2'):
            with self.subTest(delta=delta),self.assertRaises(ValidationError):
                validate_choice_variant_config({**config,'false_offset':delta},TEMPLATE,
                    [{'option_id':1,'option_text':'True'},{'option_id':2,'option_text':'False'}],question_type='TRUE_FALSE')

    def test_multi_select_requires_both_saved_correct_ids(self):
        opts=[{'option_id':i,'option_text':'placeholder'} for i in (7,8,9,10)]
        config={'kind':'ARITHMETIC_MULTI',**BASE,'distractor_deltas':[-2,3]}
        snap=build_choice_variant(config,ARITH,opts,question_type='MCQ_MULTI',chooser=lambda n:0)
        self.assertEqual(len(snap['correct_option_ids']),2)
        self.assertEqual(len(set(snap['option_texts'].values())),4)
        self.assertEqual(set(snap['correct_option_ids']).issubset({7,8,9,10}),True)
        question={'question_id':99,'question_text':ARITH,'question_type':'MCQ_MULTI',
                  'variant_config':json.dumps(config),'question_marks':10,
                  'options':[dict(option,is_correct='N') for option in opts]}
        result=apply_grading_snapshot([question],{'99':snap})[0]
        marked={int(o['option_id']) for o in result['options'] if o['is_correct']=='Y'}
        self.assertEqual(marked,set(snap['correct_option_ids']))
        self.assertEqual(_score_question(result,{},list(marked),[],[])[:2],(Decimal(10),True))
        self.assertEqual(_score_question(result,{},[next(iter(marked))],[],[])[:2],(Decimal(0),False))
        self.assertEqual(parse_snapshot(json.dumps({'version':1,'questions':{'99':snap}}))['99'],snap)
        for modified in ({**snap,'correct_option_ids':[7]}, {**snap,'correct_option_ids':[7,7]},
                         {**snap,'correct_option_ids':[7,999]}, {**snap,'leak':'hidden'}):
            with self.subTest(modified=modified),self.assertRaises(BusinessRuleError):
                parse_snapshot(json.dumps({'version':1,'questions':{'99':modified}}))

    def test_malformed_snapshot_number_is_business_error_not_unhandled(self):
        for bad in ('NaN','Infinity','oops','1.2.3'):
            payload={'version':1,'questions':{'4':{'question_text':'Calculate','expected_value':bad,'tolerance':'0'}}}
            with self.subTest(bad=bad), self.assertRaises(BusinessRuleError):
                parse_snapshot(json.dumps(payload))

    def test_variants_do_not_write_answer_keys_to_student_payload(self):
        from pathlib import Path
        text=(Path(__file__).resolve().parents[1]/'services.py').read_text()
        self.assertIn("variant.get('kind') in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE')",text)
        self.assertIn("options_by_id[option_id]['option_text']=label",text)
        self.assertNotIn("question['correct_option_ids']=",text)
        self.assertNotIn("question['correct_option_id']=",text)

if __name__=='__main__': unittest.main()
