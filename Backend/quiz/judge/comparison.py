"""Trusted output comparison for authoring and sandbox grading. No code evaluation."""
import math
import re
from collections import Counter

MODES = ('exact', 'tokens', 'unordered_tokens', 'numeric')
DEFAULT_TOLERANCE = 1e-6
_NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z', re.ASCII)

def numeric_tokens(value):
    tokens = value.split()
    if not tokens or any(len(t)>128 or not _NUMBER.fullmatch(t) for t in tokens):
        raise ValueError('Numeric mode requires finite decimal numbers only.')
    values = [float(t) for t in tokens]
    if any(not math.isfinite(v) or abs(v)>1e100 or (v==0 and any(c in "123456789" for c in re.split("[eE]", t)[0])) for t,v in zip(tokens,values)):
        raise ValueError('Numeric values must be finite and at most 1e100 in magnitude.')
    return values

def validate_comparison(case):
    mode = case.get('comparison', 'exact')
    if mode not in MODES:
        raise ValueError('Choose exact, tokens, unordered_tokens or numeric comparison.')
    result = {} if mode=='exact' else {'comparison': mode}
    for name in ('absolute_tolerance','relative_tolerance'):
        if mode != 'numeric':
            if name in case: raise ValueError('Tolerance is only available in numeric mode.')
            continue
        value = case.get(name, DEFAULT_TOLERANCE)
        if type(value) not in (int,float) or not 0 <= value <= .1 or (value != 0 and value < 1e-12):
            raise ValueError('Tolerance must be zero or between 1e-12 and 0.1.')
        result[name] = float(value)
    if mode == 'numeric':
        for expected in [case['expected_output'], *case.get('accepted_outputs', [])]:
            numeric_tokens(expected)
    return result

def advanced_matches(actual, expected, case):
    if case['comparison']=='unordered_tokens':
        return Counter(actual.split())==Counter(expected.split())
    if case['comparison']=='numeric':
        try: a,b=numeric_tokens(actual),numeric_tokens(expected)
        except ValueError: return False
        return len(a)==len(b) and all(math.isclose(x,y,rel_tol=case.get('relative_tolerance',DEFAULT_TOLERANCE),abs_tol=case.get('absolute_tolerance',DEFAULT_TOLERANCE)) for x,y in zip(a,b))
    return False
