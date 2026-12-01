"""Docker grade-mode acceptance of the actual bundled Web Studio starters.
Ten fixed trusted projects, three cases each; no Oracle or user projects.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from test_judge_native import run, PROGRAMS

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = '''
import {modularStarter} from './src/utils/consoleProject.js';
import {encodeProject} from './src/utils/projectBundle.js';
const languages=['python','c','cpp','java','javascript','typescript','go','ruby','php','perl'];
console.log(JSON.stringify(languages.map(language=>{
  const p=modularStarter(language);
  if(p.runtimeProfile!=='standard'||p.fileMode!=='multi'||!Object.keys(p.files).length) throw Error('Invalid starter layout');
  return {language, code:encodeProject(language,p.main,JSON.stringify(p.files)),
    tests:p.cases.map(c=>({input:c.input,expected_output:c.expected,comparison:c.comparison,weight:1}))};
})));'''


def scenarios(node):
    result = subprocess.run([node, '--input-type=module', '-e', GENERATOR], cwd=ROOT/'Frontend',
                            capture_output=True, encoding='utf-8', timeout=30, check=True)
    projects = json.loads(result.stdout)
    if len(projects) != 10 or {p['language'] for p in projects} != set(PROGRAMS):
        raise ValueError('Starter language coverage changed')
    for project in projects:
        lang, code, cases = project['language'], project['code'], project['tests']
        if not code.startswith('EDUSPHERE_PROJECT_V1\n') or len(cases) != 3:
            raise ValueError('Expected a three-case modular project: '+lang)
        if [(c['input'], c['expected_output'], c['comparison'], c['weight']) for c in cases] != [
            ('5\n','10\n','exact',1), ('0\n','0\n','exact',1), ('-3\n','-6\n','exact',1)]:
            raise ValueError('Starter case contract changed: '+lang)
        yield ('modular '+lang, lang, code, cases, 3, ['pass']*3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--node', default='node')
    parser.add_argument('--image', default='edusphere-quiz-judge:atlas-preview3')
    parser.add_argument('--report', required=True, type=Path)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    if args.image.startswith('-') or any(c.isspace() for c in args.image):
        parser.error('Invalid image tag')
    prepared = list(scenarios(args.node))
    if args.prepare_only:
        args.report.write_text(json.dumps({'status':'PREPARED_NOT_EXECUTED','languages':len(prepared),'expected_cases':30},indent=2),encoding='utf-8')
        print('PASS: ten modular starters and 30 expected cases prepared; Docker not executed')
        return 0
    rows=[]
    for scenario in prepared:
        row=run(args.image,'standard',scenario)
        rows.append(row)
        print(('PASS' if row['pass_'] else 'FAIL')+': '+row['scenario'],flush=True)
        if not row['pass_']:
            print(json.dumps(row,ensure_ascii=True),flush=True)
    # A passing scenario requires exact protocol-3 result equality, including
    # all three outcomes, weights and case count, in the shared native runner.
    verified_cases=sum(3 for r in rows if r['pass_'])
    status='PASS' if len(rows)==10 and verified_cases==30 else 'FAIL'
    args.report.write_text(json.dumps({'status':status,'image':args.image,'languages':len(rows),
        'expected_cases':30,'passed_cases':verified_cases,'results':rows},indent=2),encoding='utf-8')
    print(f'{verified_cases}/30 verified cases in {len(rows)} modular starter projects; report: {args.report}')
    return int(status!='PASS')


if __name__=='__main__':
    sys.exit(main())
