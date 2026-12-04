"""Transactional, instructor-only, bounded question-bank import.

Dry-run and commit run the same validation. All imported questions are new,
unattached author-owned questions; never import grading or student responses.
"""
import re
import hashlib, json, hmac
from django.conf import settings
from .rc3b_exchange import TYPES, EXTRA_TYPES, extra_config, persist_extra
from core.exceptions import ValidationError
from core.constants import Roles
from accounts.authorization import require_role
from database.connection import oracle_transaction
from .services import QuizService
from .coding_judge import validate_config, CodingConfigurationError

MAX_IMPORT = 50
MAX_TEXT = 12000


def question_fingerprint(question_type, text):
    # Collapses trivial whitespace/case differences while keeping type distinct.
    return (question_type, ' '.join(text.split()).casefold())


def normalize_import(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get('questions'), list):
        raise ValidationError('Upload an object with a questions array.')
    raw = payload['questions']
    if not 1 <= len(raw) <= MAX_IMPORT:
        raise ValidationError('Import 1–50 questions at a time.')
    prepared = []
    seen = set()
    for n, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise ValidationError(f'Row {n}: question must be an object.')
        if 'import_row_error' in item:
            raise ValidationError(f'Row {n}: CSV row could not be parsed; remove or correct it before importing.')
        kind = item.get('question_type', 'MCQ_SINGLE')
        if kind not in TYPES:
            raise ValidationError(f'Row {n}: unsupported question type.')
        text = item.get('question_text')
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= MAX_TEXT:
            raise ValidationError(f'Row {n}: question_text must be 1–12000 characters.')
        text = text.strip()
        fingerprint = question_fingerprint(kind, text)
        if fingerprint in seen:
            raise ValidationError(f'Row {n}: duplicate question text and type in this batch.')
        seen.add(fingerprint)
        topic = item.get('topic', '')
        if not isinstance(topic, str) or len(topic.strip()) > 80 or (topic.strip() and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _./-]{0,79}', topic.strip())):
            raise ValidationError(f'Row {n}: invalid topic label.')
        normal = {'question_text': text, 'question_type': kind, 'topic': topic.strip()}
        if kind in ('MCQ_SINGLE', 'MCQ_MULTI'):
            choices = item.get('options')
            if not isinstance(choices, list) or not 2 <= len(choices) <= 12:
                raise ValidationError(f'Row {n}: provide 2–12 options.')
            cleaned = []
            for option in choices:
                if (not isinstance(option, dict) or not isinstance(option.get('text'), str) or
                        not 1 <= len(option['text'].strip()) <= 1000 or type(option.get('correct')) is not bool):
                    raise ValidationError(f'Row {n}: each option needs text and a boolean correct flag.')
                cleaned.append({'text': option['text'].strip(), 'correct': option['correct']})
            if len({o['text'].casefold() for o in cleaned}) != len(cleaned):
                raise ValidationError(f'Row {n}: duplicate answer options.')
            correct_count = sum(o['correct'] for o in cleaned)
            if (kind == 'MCQ_SINGLE' and correct_count != 1) or (kind == 'MCQ_MULTI' and correct_count < 1):
                raise ValidationError(f'Row {n}: invalid number of correct answers.')
            normal['options'] = cleaned
        elif kind == 'TRUE_FALSE':
            correct = item.get('true_false_correct')
            if correct not in ('YES', 'NO'):
                raise ValidationError(f'Row {n}: true_false_correct must be YES or NO.')
            normal['true_false_correct'] = correct
        elif kind in EXTRA_TYPES:
            normal.update(extra_config(kind,item))
        else:
            try:
                normal['coding_config'] = validate_config(item.get('coding_config'))
            except (CodingConfigurationError, TypeError, ValueError) as e:
                raise ValidationError(f'Row {n}: coding configuration invalid: {e}') from e
        prepared.append(normal)
    return prepared


def run_import(user, payload):
    require_role(user.role, [Roles.INSTRUCTOR, Roles.ADMIN])
    if not isinstance(payload, dict):
        raise ValidationError('Provide a question batch.')
    dry_run = payload.get('dry_run')
    if type(dry_run) is not bool:
        raise ValidationError('dry_run must explicitly be true or false.')
    errors = []
    if dry_run:
        raw = payload.get('questions')
        if not isinstance(raw,list) or not 1 <= len(raw) <= MAX_IMPORT:
            raise ValidationError('Import 1–50 questions at a time.')
        prepared, source_rows, seen = [], [], set()
        for i,item in enumerate(raw,1):
            try:
                q = normalize_import({'questions':[item]})[0]
                fingerprint = question_fingerprint(q['question_type'],q['question_text'])
                if fingerprint in seen:
                    raise ValidationError('Duplicate question within this batch.')
                seen.add(fingerprint)
                prepared.append(q); source_rows.append(i)
            except ValidationError as exc:
                errors.append({'row':i,'message':str(exc).removeprefix('Row 1: ')})
    else:
        prepared = normalize_import(payload)
        source_rows = list(range(1,len(prepared)+1))
    # Compare against the SAME instructor-authorized question bank shown in the UI.
    # Warnings do not expose questions outside their existing read permissions.
    accessible_bank = QuizService.question_bank(user.role, user.instructor_id, user.user_id)
    existing = {}
    for q in accessible_bank:
        kind = str(q.get('question_type') or '')
        text = str(q.get('question_text') or '')
        existing.setdefault(question_fingerprint(kind,text),[]).append(int(q['question_id']))
    duplicates = [{'row':index,'matching_question_ids':existing[question_fingerprint(q['question_type'],q['question_text'])][:10]}
                  for index,q in zip(source_rows,prepared)
                  if question_fingerprint(q['question_type'],q['question_text']) in existing]
    result = {'count': len(prepared), 'duplicates':duplicates, 'errors':errors,
              'types': {kind: sum(x['question_type'] == kind for x in prepared)
               for kind in TYPES},
              'preview': [{'row': i, 'question_type': q['question_type'], 'question_text': q['question_text'][:180],
                           'topic': q['topic'], 'option_count': len(q.get('options', [])),
                           'coding_test_count': len(q.get('coding_config', {}).get('tests', []))}
                          for i, q in zip(source_rows,prepared)]}
    if dry_run:
        return {**result, 'dry_run': True, 'created_ids': [], 'preview_token': preview_token(user,prepared) if not errors else None}
    token=payload.get('preview_token')
    if token is not None and (not isinstance(token,str) or not hmac.compare_digest(token,preview_token(user,prepared))):
        raise ValidationError('Question batch changed after preview. Validate again.')
    if duplicates and payload.get('acknowledge_duplicates') is not True:
        raise ValidationError('Some questions already exist in your bank. Review the duplicate warnings and explicitly acknowledge duplicates before creating new copies.')
    ids = []
    # One Oracle unit of work. If a row fails, no partial batch survives.
    with oracle_transaction():
        for q in prepared:
            created = QuizService.create_question(
                user_id=user.user_id, user_role=user.role, instructor_id=user.instructor_id,
                question_text=q['question_text'], question_type=q['question_type'],
                true_false_correct=q.get('true_false_correct'), options=q.get('options'),
                coding_config=q.get('coding_config'),
            )
            qid = int(created['question_id'])
            persist_extra(QuizService,user,qid,q)
            if q['topic']:
                QuizService.configure_question_topic(user.role, qid, user.instructor_id,
                                                    user.user_id, q['topic'])
            ids.append(qid)
    return {**result, 'dry_run': False, 'created_ids': ids}


def preview_token(user,prepared):
    body=json.dumps([str(user.user_id),prepared],sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False,default=str).encode('utf-8')
    return hmac.new(settings.SECRET_KEY.encode(),b'rc3b-question-import:'+body,hashlib.sha256).hexdigest()
