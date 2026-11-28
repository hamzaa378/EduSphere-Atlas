"""Offline structural guardrails; live Oracle/staging tests required separately."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[3]


def source(rel):
    return (ROOT / rel).read_text(encoding='utf-8')


class PracticeActivityContractTests(unittest.TestCase):


    def test_quiz_mark_sync_skips_practice(self):
        grader = source('Backend/quiz/auto_grader.py')
        self.assertGreaterEqual(grader.count('if attempt["component_id"] is not None:'),3)
        svc = source('Backend/quiz/services.py')
        self.assertIn('if grading["component_id"] is not None:',svc)

    def test_instructor_practice_paths_and_authorization(self):
        svc = source('Backend/assignments/services.py')
        self.assertIn('student_has_assignment_offering(student_id',svc)
        self.assertIn('instructor_owns_offering(instructor_id',svc)
        self.assertIn('record_submission_feedback',svc)
        quiz = source('Backend/quiz/services.py')
        self.assertIn('offering_id=actual_offering if component_id is None else None',quiz)

    def test_workspace_lists_practice_and_graded(self):
        view = source('Frontend/src/views/OfferingWorkspaceView.vue')
        self.assertIn('api.quizzes.listOffering(offeringId.value)',view)
        self.assertIn('api.assignments.listOffering(offeringId.value)',view)
        self.assertIn('mode:\'PRACTICE\'',source('Frontend/src/components/workspace/WorkspaceQuizzesTab.vue'))
        self.assertIn('mode:\'PRACTICE\'',source('Frontend/src/components/workspace/WorkspaceAssignmentsTab.vue'))
        self.assertIn('listOffering',source('Frontend/src/views/instructor/QuestionBankView.vue'))

    def test_coding_and_pending_resume_preserved(self):
        view = source('Frontend/src/views/student/QuizAttemptView.vue')
        for text in ('StudioProjectEditor','customInputs','pendingAttempt','finalizePending'):
            self.assertIn(text,view)
        self.assertIn('Compile & Run',source('Frontend/src/components/StudioProjectEditor.vue'))
        api = source('Frontend/src/services/api.js')
        for text in ('runCoding','pendingAttempt','listOffering'):
            self.assertIn(text,api)

if __name__ == '__main__':
    unittest.main()
