"""Opt-in Docker smoke test using fixed trusted Python samples, never learner code.
No database access or credential output. Not a penetration/isolation certificate.
"""
import os,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django
    django.setup()
    from quiz.coding_judge import evaluate_code,run_custom_code
    cfg=json.dumps({'languages':['python'],'tests':[{'input':'4\n','expected_output':'16\n','weight':1,'hidden':True},{'input':'5\n','expected_output':'25\n','weight':1,'hidden':False}]})
    answer=json.dumps({'language':'python','code':'n=int(input())\nprint(n*n)'})
    marks,correct,note=evaluate_code(cfg,answer,10)
    if str(marks)!='10.00' or not correct or not note.startswith('Passed 2/2 test cases.'):raise RuntimeError('Unexpected grade')
    scratch=run_custom_code('python','n=int(input())\nprint(n*n)','7\n',runtime_profile='standard')
    if scratch['status']!='success' or scratch['stdout'].strip()!='49':raise RuntimeError('Unexpected scratch result')
    print('PASS: fixed Python grading and scratch Docker smoke test. Network isolation, escape resistance, concurrent load and optional runtimes not certified.');return 0
if __name__=='__main__':
    try:sys.exit(main())
    except Exception:
        print('REVIEW: Docker judge smoke failed or unavailable. Verify configured image and Docker locally.');sys.exit(1)
