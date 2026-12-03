"""Opt-in administrator-only append-only automatic grading evidence.

Uses the existing transactional PR_LOG_ACTIVITY and administrator audit view.
No raw student source, input, expected output, stdout or stderr. Never place
these records in student grading notes. Historical records are not backfilled.
"""
import hashlib
import json
import os
from quiz.verdict_summary import OUTCOMES


def enabled():
    return os.getenv('QUIZ_JUDGE_PRIVATE_VERDICT_HISTORY', 'false').strip().lower() == 'true'


def evidence_payload(kind, identifiers, raw_config, diagnostics):
    expected = {'assignment': {'assignment_id','student_id','version'},
                'quiz': {'attempt_id','question_id','grading_id'}}
    if kind not in expected or set(identifiers) != expected[kind] or any(type(v) is not int or not 1 <= v <= 2147483647 for v in identifiers.values()):
        raise ValueError('Invalid verdict history identity.')
    if not isinstance(diagnostics,list) or not 1 <= len(diagnostics) <= 20:
        raise ValueError('Invalid verdict history cases.')
    rows=[]
    for index,row in enumerate(diagnostics,1):
        if (not isinstance(row,dict) or set(row) != {'case_number','hidden','weight','outcome','earned_weight'}
                or type(row['case_number']) is not int or row['case_number'] != index
                or type(row['hidden']) is not bool or type(row['weight']) is not int or not 1 <= row['weight'] <= 100
                or row['outcome'] not in OUTCOMES or type(row['earned_weight']) is not int
                or row['earned_weight'] != (row['weight'] if row['outcome']=='pass' else 0)):
            raise ValueError('Invalid verdict history case.')
        rows.append([index, int(row['hidden']), row['weight'], OUTCOMES.index(row['outcome'])])
    if any(r[-1]==OUTCOMES.index('compile_error') for r in rows) and not all(r[-1]==OUTCOMES.index('compile_error') for r in rows):
        raise ValueError('Inconsistent compilation evidence.')
    payload=json.dumps({'v':1,'kind':kind,**identifiers,'config_sha256':hashlib.sha256(str(raw_config).encode('utf-8')).hexdigest(),'cases':rows},separators=(',',':'),sort_keys=True)
    if len(payload.encode('utf-8'))>1000:
        raise ValueError('Verdict history exceeds audit storage bound.')
    return payload


def append_history(actor, kind, identifiers, raw_config, diagnostics):
    if not diagnostics:
        return False  # legacy aggregate-only/invalid source: no invented case evidence
    from core.audit import log_activity
    log_activity(int(actor), 'PROGRAMMING_VERDICT_V1', evidence_payload(kind, identifiers, raw_config, diagnostics))
    return True
