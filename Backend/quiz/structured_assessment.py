"""Bounded Python function and SQLite SELECT assessment adapters.

Only validation and source preparation happen on the host. Student code and SQL
are executed exclusively by the existing Docker custom runner. Expected answers
never form part of the generated source or container input.
"""
import ast
import json
import keyword
import math
import re
from quiz.project_bundle import pack, unpack

IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,39}\Z', re.ASCII)


def canonical(value):
    # Strict JSON values, deterministic object ordering. No float tolerances.
    def check(v, depth=0):
        if depth > 12: raise ValueError('JSON nesting exceeds limit.')
        if v is None or type(v) is bool: return
        if type(v) is str:
            v.encode('utf-8')
            return
        if type(v) is int and abs(v) <= 2**53-1: return
        if type(v) is float and math.isfinite(v) and abs(v) <= 2**53-1: return
        if isinstance(v, list) and len(v) <= 256:
            for x in v: check(x, depth+1)
            return
        if isinstance(v, dict) and len(v) <= 64 and all(isinstance(k,str) for k in v):
            for x in v.values(): check(x, depth+1)
            return
        raise ValueError('Unsupported or oversized JSON value.')
    check(value)
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def identifier(name):
    return isinstance(name,str) and bool(IDENT.fullmatch(name)) and not name.lower().startswith('sqlite_')


def validate_fixture(value):
    if not isinstance(value,dict) or set(value) != {'tables'} or not isinstance(value['tables'],list) or not 1 <= len(value['tables']) <= 4:
        raise ValueError('SQL input requires one to four declarative tables.')
    seen=set()
    for table in value['tables']:
        if not isinstance(table,dict) or set(table) != {'name','columns','rows'}: raise ValueError('Invalid table fixture.')
        name, columns, rows = (table[k] for k in ('name','columns','rows'))
        if not identifier(name) or name.lower() in seen: raise ValueError('Invalid or repeated table name.')
        seen.add(name.lower())
        if not isinstance(columns,list) or not 1 <= len(columns) <= 12 or any(not identifier(c) for c in columns) or len({c.lower() for c in columns}) != len(columns):
            raise ValueError('Invalid column names.')
        if not isinstance(rows,list) or len(rows)>100: raise ValueError('Too many fixture rows.')
        for row in rows:
            if not isinstance(row,list) or len(row)!=len(columns) or any(type(x) not in (str,int,float,type(None)) for x in row): raise ValueError('Invalid fixture row.')
    canonical(value)


def strict_json(text):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result: raise ValueError('Duplicate JSON key.')
            result[key]=value
        return result
    return json.loads(text,object_pairs_hook=pairs)


def normalize_structured(config, normalized):
    mode=config.get('assessment_mode','console')
    if mode == 'console':
        if 'function_signature' in config: raise ValueError('Function signature requires function mode.')
        return normalized
    if mode not in ('python_function','sqlite_select') or normalized['languages'] != ['python']:
        raise ValueError('Structured assessments require the Python carrier language.')
    normalized['assessment_mode']=mode
    if mode=='python_function':
        sig=config.get('function_signature')
        if not isinstance(sig,dict) or set(sig)!={'name','parameters'} or not identifier(sig['name']) or keyword.iskeyword(sig['name']): raise ValueError('Invalid function signature.')
        params=sig['parameters']
        if not isinstance(params,list) or len(params)>8 or any(not identifier(p) or keyword.iskeyword(p) for p in params) or len(set(params))!=len(params): raise ValueError('Invalid function parameters.')
        normalized['function_signature']={'name':sig['name'],'parameters':params}
    elif 'function_signature' in config: raise ValueError('SQL does not take a function signature.')
    for case in normalized['tests']:
        if case.get('comparison','exact')!='exact' or case.get('accepted_outputs'): raise ValueError('Structured assessments use exact canonical JSON comparison only.')
        try:
            value=strict_json(case['input']); expected=strict_json(case['expected_output'])
            if mode=='python_function':
                if not isinstance(value,list) or len(value)!=len(params): raise ValueError('Case input must be a JSON positional argument array.')
            else:
                validate_fixture(value)
                if not isinstance(expected,list) or any(not isinstance(r,list) for r in expected) or len(expected)>100: raise ValueError('SQL expected output must be a JSON array of rows (at most 100).')
            case['input']=canonical(value); case['expected_output']=canonical(expected)
            if len(case['input'].encode())>4096 or len(case['expected_output'].encode())>8192: raise ValueError('Canonical JSON exceeds case limits.')
        except (TypeError,ValueError,RecursionError,UnicodeError) as exc: raise ValueError('Invalid structured case: '+str(exc)) from exc
    return normalized


FUNCTION_RUNNER = '''import contextlib, importlib, inspect, os, json, sys
args = json.loads(sys.stdin.read())
with open(os.devnull,"w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
    mod = importlib.import_module("student_solution")
    func = getattr(mod, NAME)
    sig = inspect.signature(func)
    if list(sig.parameters) != PARAMS or any(p.kind not in (p.POSITIONAL_ONLY,p.POSITIONAL_OR_KEYWORD) or p.default is not p.empty for p in sig.parameters.values()):
        raise ValueError("Function signature mismatch")
    result = func(*args)
print(json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False))
'''

SQL_RUNNER = '''import json, sqlite3, sys
fixture = json.loads(sys.stdin.read())
query = QUERY
con = sqlite3.connect(":memory:")
con.enable_load_extension(False)
# Bound expression size, output objects, SQL length, and statement complexity.
con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
con.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 16000)
con.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 64)
con.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 64)
con.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 16)
con.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
con.execute("PRAGMA trusted_schema=OFF")
for table in fixture["tables"]:
    cols = ",".join('"'+c+'"' for c in table["columns"])
    name = '"'+table["name"]+'"'
    con.execute("CREATE TABLE "+name+" ("+cols+")")
    con.executemany("INSERT INTO "+name+" VALUES ("+",".join("?" for _ in table["columns"])+")", table["rows"])
con.commit()
con.execute("PRAGMA query_only=ON")
tables = {t["name"].lower() for t in fixture["tables"]}
functions = {"abs","avg","coalesce","count","ifnull","length","lower","ltrim","max","min","nullif","replace","round","rtrim","substr","sum","total","trim","upper","like","glob","typeof"}
def authorize(action, a, b, db, trigger):
    if action == sqlite3.SQLITE_SELECT: return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and (a or "").lower() in tables and (db == "main" or (db is None and b == "")): return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and (b or "").lower() in functions: return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY
con.set_authorizer(authorize)
budget = [0]
def progress():
    budget[0] += 1
    return int(budget[0] > 1000)
con.set_progress_handler(progress, 1000)
cur = con.execute(query)
if cur.description is None: raise ValueError("Expected a SELECT result")
rows = cur.fetchmany(101)
if len(rows)>100: raise ValueError("Too many result rows")
print(json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False))
'''


def prepare_answer(config, answer):
    """Create an ordinary Python project for the existing custom worker."""
    mode=config.get('assessment_mode','console')
    if mode=='console': return answer
    project=unpack('python',answer['code'])
    if project['files']: raise ValueError('Structured assessments currently require a single source file.')
    source=project['main']
    if len(source.encode())>12000: raise ValueError('Structured source exceeds 12 KB.')
    if mode=='python_function':
        sig=config['function_signature']
        try: tree=ast.parse(source)
        except (SyntaxError,ValueError,RecursionError) as exc: raise ValueError('Invalid Python function source.') from exc
        matches=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==sig['name']]
        if len(matches)!=1 or not isinstance(matches[0],ast.FunctionDef): raise ValueError('Required function definition is missing or ambiguous.')
        node=matches[0]; args=node.args
        if ([a.arg for a in args.posonlyargs+args.args]!=sig['parameters'] or args.vararg or args.kwarg or args.kwonlyargs or args.defaults or node.decorator_list): raise ValueError('Required function signature does not match.')
        main='NAME = '+repr(sig['name'])+'\nPARAMS = '+repr(sig['parameters'])+'\n'+FUNCTION_RUNNER
        return {'language':'python','code':pack('python',main,{'student_solution.py':source})}
    if mode=='sqlite_select':
        if not source.strip() or '\x00' in source: raise ValueError('Enter a single SQLite SELECT query.')
        return {'language':'python','code':'QUERY = '+repr(source)+'\n'+SQL_RUNNER}
    raise ValueError('Unsupported structured mode.')
