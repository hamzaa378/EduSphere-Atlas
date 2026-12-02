"""Opt-in RC1-C native host-comparison gate using only fixed trusted programs.
No Oracle, credentials, existing student submissions or arbitrary code inputs.
Run before enabling QUIZ_JUDGE_ISOLATED_CASES in an application environment.
"""
import argparse
import json
from pathlib import Path
import sys
from decimal import Decimal
from time import monotonic
from test_judge_native import PROGRAMS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Backend'))
from quiz import coding_judge as judge


def case(expected='42', **kwargs):
    return {'input': '', 'expected_output': expected, 'weight': 1, 'hidden': True, **kwargs}


def scenarios():
    for language, code in PROGRAMS.items():
        yield language, language, code, [case()], ['pass']
    from quiz.project_bundle import pack
    ts = pack('typescript', 'import { twice } from "./helper"; const fs = require("fs"); console.log(twice(Number(fs.readFileSync(0,"utf8"))));',
              {'helper.ts':'export const twice = (n:number) => 2*n;'})
    yield 'typescript multi-file', 'typescript', ts, [case('10',input='5'),case('0',input='0'),case('-6',input='-3')], ['pass']*3
    yield 'weighted partial', 'python', 'print(42)', [case(weight=3),case('43',weight=7)], ['pass','wrong_output']
    yield 'numeric and alternative', 'python', 'print(input())', [case('3.141593',input='3.141592',comparison='numeric'),case('a b',input='b a',accepted_outputs=['b a'],comparison='tokens')], ['pass','pass']
    yield 'unordered multiplicity', 'python', 'print("2 1 2")', [case('1 2 2',comparison='unordered_tokens'),case('1 1 2',comparison='unordered_tokens')], ['pass','wrong_output']
    yield 'unicode input', 'python', 'print(input())', [case('éλ',input='éλ')], ['pass']
    yield 'runtime failure', 'python', 'raise ValueError("fixed test")', [case()], ['runtime_error']
    yield 'compile failure', 'c', 'int main( {', [case(),case()], ['compile_error','compile_error']
    # Benign file fixture: a separate container must not retain the previous case's file.
    yield 'case state isolation', 'python', ('from pathlib import Path\np=Path("case_fixture.txt")\n'
        'if input()=="write":\n p.write_text("fixture")\n print("written")\n'
        'else:\n print("present" if p.exists() else "absent")'), [case('written',input='write'),case('absent',input='check')], ['pass','pass']
    yield 'case time limit', 'python', 'import time\ntime.sleep(5)', [case()], ['time_limit']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image',default='edusphere-quiz-judge:atlas-preview3')
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--prepare-only',action='store_true')
    args=parser.parse_args()
    if not args.image or args.image.startswith('-') or any(c.isspace() for c in args.image): parser.error('Invalid image')
    prepared=list(scenarios()); case_count=sum(len(row[3]) for row in prepared)
    for _, language, code, cases, outcomes in prepared:
        judge.validate_config({'languages':[language],'tests':cases})
        judge.validate_submission({'language':language,'code':code},[language])
        if len(cases)!=len(outcomes): raise ValueError('Invalid native fixture')
    if args.prepare_only:
        args.report.write_text(json.dumps({'status':'PREPARED_NOT_EXECUTED','scenarios':len(prepared),'cases':case_count},indent=2),encoding='utf-8')
        print(f'PASS: {len(prepared)} scenarios, {case_count} cases prepared; Docker not executed')
        return 0
    from django.conf import settings
    settings.configure(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_ISOLATED_CASES=True,QUIZ_JUDGE_IMAGE=args.image)
    rows=[]
    for label,language,code,cases,outcomes in prepared:
        start=monotonic(); diagnostics=[]
        try:
            marks,correct,_=judge.evaluate_code(json.dumps({'languages':[language],'tests':cases}),json.dumps({'language':language,'code':code}),10,instructor_diagnostics=diagnostics)
            actual=[x['outcome'] for x in diagnostics]
            weight=sum(c['weight'] for c,x in zip(cases,outcomes) if x=='pass')
            expected=(Decimal(10)*weight/sum(c['weight'] for c in cases)).quantize(Decimal('.01'),rounding=judge.ROUND_HALF_UP)
            passed=actual==outcomes and marks==expected and correct==all(x=='pass' for x in outcomes)
            row={'scenario':label,'pass_':passed,'expected_outcomes':outcomes,'actual_outcomes':actual,'expected_marks':str(expected),'actual_marks':str(marks)}
        except (judge.JudgeUnavailable,judge.CodingConfigurationError) as exc:
            row={'scenario':label,'pass_':False,'error':str(exc)}
        row['elapsed_seconds']=round(monotonic()-start,3);rows.append(row)
        print(('PASS: ' if row['pass_'] else 'FAIL: ')+label,flush=True)
    passed=sum(r['pass_'] for r in rows)
    verified_cases=sum(len(spec[3]) for spec,row in zip(prepared,rows) if row['pass_'])
    status='PASS' if passed==len(prepared) else 'FAIL'
    args.report.write_text(json.dumps({'status':status,'image':args.image,'scenarios':len(rows),'passed_scenarios':passed,'expected_cases':case_count,'passed_cases':verified_cases,'results':rows},indent=2),encoding='utf-8')
    print(f'{passed}/{len(rows)} scenarios; {verified_cases}/{case_count} case outcomes; report: {args.report}')
    return int(status!='PASS')


if __name__=='__main__': sys.exit(main())
