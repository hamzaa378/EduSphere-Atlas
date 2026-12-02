"""Versioned aggregate evidence stored in the existing 1000-byte grading note.
No hidden-case indices, inputs, outputs, source or raw stderr are persisted.
Historical/aggregate-only records are never reconstructed as detailed verdicts.
"""
import re
from collections import Counter

OUTCOMES=('pass','wrong_output','runtime_error','time_limit','output_limit','compile_error')
_PATTERN=re.compile(r'\[verdict-v1: pass=(\d{1,2}), wrong_output=(\d{1,2}), runtime_error=(\d{1,2}), time_limit=(\d{1,2}), output_limit=(\d{1,2}), compile_error=(\d{1,2})\]\Z')


def attach_verdict_counts(note, outcomes):
    if not 1<=len(outcomes)<=20 or any(x not in OUTCOMES for x in outcomes):
        raise ValueError('Invalid verdict evidence.')
    counts=Counter(outcomes)
    suffix='[verdict-v1: '+', '.join(f'{key}={counts[key]}' for key in OUTCOMES)+']'
    result=note+' '+suffix
    if len(result.encode('utf-8'))>1000: raise ValueError('Verdict note exceeds storage bound.')
    return result


def read_verdict_counts(note):
    if not isinstance(note,str): return None
    match=_PATTERN.search(note)
    if not match: return None
    counts=dict(zip(OUTCOMES,map(int,match.groups())))
    if not 1<=sum(counts.values())<=20 or (counts['compile_error'] and counts['compile_error']!=sum(counts.values())): return None
    return counts


def merge_review_note(previous, feedback):
    """Keep server-generated automatic counts even after a manual mark override."""
    if '[verdict-v1:' in feedback.lower():
        raise ValueError('The automatic verdict marker is reserved by the grader.')
    counts=read_verdict_counts(previous)
    if counts is None: return feedback
    suffix='[verdict-v1: '+', '.join(f'{key}={counts[key]}' for key in OUTCOMES)+']'
    note=feedback+' '+suffix
    if len(note.encode('utf-8'))>1000:
        raise ValueError('Shorten feedback to preserve the recorded automatic verdicts within 1000 bytes.')
    return note
