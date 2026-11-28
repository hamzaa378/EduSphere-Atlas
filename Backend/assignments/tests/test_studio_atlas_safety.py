"""Offline safety checks for course-only scoring and URL validation.

Integration with Oracle 21c and the browser remains a separate acceptance gate.
"""
from pathlib import Path
import importlib.util
import unittest

ROOT = Path(__file__).resolve().parents[3]


class StudioAtlasSafetyTests(unittest.TestCase):
    def test_hosted_url_validation(self):
        # Core exception dependencies are simple and available offline.
        import sys
        sys.path.insert(0, str(ROOT / 'Backend'))
        from core.validators import validate_hosted_url
        from core.exceptions import ValidationError
        self.assertEqual(validate_hosted_url(' https://example.org/file.pdf '), 'https://example.org/file.pdf')
        self.assertIsNone(validate_hosted_url(None, required=False))
        for bad in ('javascript:alert(1)', 'data:text/html,x', 'file:///tmp/a',
                    'https://admin:password@example.com/', 'https://example.com\\ninvalid',
                    'https://example.com:wrong/x', 'https://', 'x'*501, None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValidationError):
                    validate_hosted_url(bad)


    def test_practice_assignment_write_never_updates_student_mark(self):
        source=(ROOT/'Backend/assignments/repository.py').read_text()
        start=source.index('def record_submission_feedback(')
        self.assertNotIn('object_name("STUDENT_MARK")', source[start:])
        self.assertIn('COMPONENT_ID IS NULL',source[start:])
        svc=(ROOT/'Backend/assignments/services.py').read_text()
        self.assertIn('instructor_owns_offering(instructor_id, assignment',svc)
        self.assertIn('student_has_assignment_offering(student_id, assignment',svc)
        self.assertIn('prepare_submission(submission_kind',svc)

    def test_materials_honor_course_ownership(self):
        service=(ROOT/'Backend/materials/services.py').read_text()
        view=(ROOT/'Backend/materials/views.py').read_text()
        for label in ('_authorize_read', 'student_has_offering', 'instructor_owns_offering'):
            self.assertIn(label,service)
        for label in ('request.user.role','request.user.student_id','request.user.instructor_id'):
            self.assertIn(label,view)

    def test_ui_course_only_score_and_grade_separation(self):
        tab=(ROOT/'Frontend/src/components/workspace/WorkspaceAssignmentsTab.vue').read_text()
        self.assertIn("practice_max_marks:createForm.mode==='PRACTICE'?createForm.practice_max_marks:null",tab)
        self.assertIn('submission_kind',tab)
        self.assertIn('savingRow',tab)
        quiz=(ROOT/'Backend/quiz/services.py').read_text()
        self.assertIn('if grading["component_id"] is not None:',quiz)
        self.assertIn('is_practice = grading[\'component_id\'] is None',quiz)


if __name__ == '__main__':
    unittest.main()
