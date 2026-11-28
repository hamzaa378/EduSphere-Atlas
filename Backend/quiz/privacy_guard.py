"""Fail-closed check for a live student's unsubmitted quiz-content response.

Legitimate public code samples can include expected_output, so do not block
that key. These other names must never appear in an active attempt payload.
The quiz service already uses an explicit allow-list; this is defense in depth
if later authors accidentally add internal repository fields.
"""
from core.exceptions import DatabaseError

_FORBIDDEN = frozenset({
    'answer_key', 'correct_answer', 'correct_answers', 'correct_option_id',
    'is_correct', 'match_key', 'numeric_expected_value', 'expected_value',
    'keyword_text', 'coding_config', 'hidden_tests', 'secret_tests',
    'reference_solution', 'reference_code', 'rubric_scores', 'rubric_total',
    'final_marks', 'auto_marks', 'marks_obtained',
})


def assert_student_quiz_payload_safe(payload):
    def inspect(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if str(key).lower() in _FORBIDDEN:
                    raise DatabaseError('A quiz privacy check blocked an unsafe response.')
                inspect(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                inspect(item)
    inspect(payload)
