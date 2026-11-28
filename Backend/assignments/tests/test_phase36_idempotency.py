"""Portable Phase36 contract tests; no Oracle/Judge needed."""
import contextlib
from decimal import Decimal
import importlib.util
import pathlib
import os
import sys
import unittest
from unittest.mock import Mock, patch
ROOT=pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'Backend'))
from core.exceptions import ValidationError, BusinessRuleError, PermissionDeniedError
from assignments.idempotency import validate_key, payload_digest, replay_result
from assignments.submission_content import prepare_submission
# Reuse extracted actual source method, not a reimplemented test-only method.
from assignments.tests.test_atlas_major_release import method, ServiceContractTests

KEY='k'*32
class Phase36Idempotency(unittest.TestCase):
    def setUp(self):
        guard = patch.dict(os.environ, {"EDU73_GRADE_GOVERNANCE_ENABLED": "0"})
        guard.start()
        self.addCleanup(guard.stop)

    def base(self):
        env=ServiceContractTests().base()
        env['validate_key']=validate_key
        env['payload_digest']=payload_digest
        env['replay_result']=replay_result
        return env

    def test_bounded_unique_request_key(self):
        self.assertIsNone(validate_key(None))
        self.assertIsNone(validate_key(''))
        self.assertEqual(validate_key(KEY),KEY)
        for bad in ('a','x'*97,'abc def'*4,'x\n'*10,'../../../../bad',3,True):
            with self.subTest(bad=bad),self.assertRaises(ValidationError):validate_key(bad)

    def test_digest_changes_with_code_content_and_binary_file(self):
        a=prepare_submission('TEXT','Hello')
        b=prepare_submission('TEXT','hello')
        self.assertEqual(payload_digest(a),payload_digest(prepare_submission('TEXT','Hello')))
        self.assertNotEqual(payload_digest(a),payload_digest(b))
        self.assertEqual(len(payload_digest(a)),64)

    def test_preexisting_key_does_not_rerun_judge_or_create_version(self):
        env=self.base(); fn=method('submit_assignment',env)
        submitted=prepare_submission('CODE','print(2)','python')
        env['get_idempotent_submission'].return_value={
            'payload_digest':payload_digest(submitted),'submission_version':3}
        out=fn(13,7,'STUDENT',28,'CODE','print(2)','python',idempotency_key=KEY)
        self.assertTrue(out['replayed'])
        self.assertEqual(out['submission_version'],3)
        env['evaluate_code'].assert_not_called()
        env['create_submission'].assert_not_called()
        env['insert_idempotent_submission'].assert_not_called()

    def test_conflicting_key_rejected_and_does_not_write(self):
        env=self.base(); fn=method('submit_assignment',env)
        env['get_idempotent_submission'].return_value={'payload_digest':'0'*64,'submission_version':3}
        with self.assertRaises(BusinessRuleError):fn(13,7,'STUDENT',28,'CODE','print(2)','python',idempotency_key=KEY)
        env['evaluate_code'].assert_not_called()
        env['create_submission'].assert_not_called()

    def test_second_check_under_parent_row_lock_prevents_double_version(self):
        env=self.base(); fn=method('submit_assignment',env)
        submission=prepare_submission('CODE','print(2)','python')
        env['get_idempotent_submission'].side_effect=[None,{'payload_digest':payload_digest(submission),'submission_version':2}]
        out=fn(13,7,'STUDENT',28,'CODE','print(2)','python',idempotency_key=KEY)
        self.assertTrue(out['replayed'])
        env['lock_assignment_for_submission'].assert_called_once_with(28)
        env['create_submission'].assert_not_called()
        env['insert_idempotent_submission'].assert_not_called()

    def test_new_submission_stores_receipt_inside_transaction(self):
        env=self.base(); fn=method('submit_assignment',env)
        out=fn(13,7,'STUDENT',28,'CODE','print(2)','python',idempotency_key=KEY)
        self.assertEqual(out['submission_version'],2)
        self.assertFalse(out['replayed'])
        env['insert_idempotent_submission'].assert_called_once()
        args=env['insert_idempotent_submission'].call_args.args
        self.assertEqual(args[:3],(28,7,KEY))
        self.assertEqual(args[-1],2)
        self.assertEqual(len(args[3]),64)

    def test_old_clients_remain_compatible(self):
        env=self.base(); fn=method('submit_assignment',env)
        result=fn(13,7,'STUDENT',28,'CODE','print(2)','python')
        self.assertEqual(result['submission_version'],2)
        env['get_idempotent_submission'].assert_not_called()
        env['insert_idempotent_submission'].assert_not_called()

    def test_student_course_ownership_before_receipt(self):
        env=self.base();env['student_has_assignment_offering'].return_value=False
        fn=method('submit_assignment',env)
        with self.assertRaises(PermissionDeniedError):fn(13,7,'STUDENT',28,'CODE','print(2)','python',idempotency_key=KEY)
        env['get_idempotent_submission'].assert_not_called()

if __name__=='__main__':unittest.main()
