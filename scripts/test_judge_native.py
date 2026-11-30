"""Native Docker acceptance for fixed trusted programs. No Oracle or user code."""
import argparse,json,subprocess,uuid,sys
from pathlib import Path
PROGRAMS={
 'python':'print(42)', 'c':'#include <stdio.h>\nint main(void){puts("42");return 0;}',
 'cpp':'#include <iostream>\nint main(){std::cout<<42<<"\\n";}',
 'java':'public class Main { public static void main(String[] args){System.out.println(42);} }',
 'javascript':'console.log(42)', 'typescript':'console.log(42)',
 'go':'package main\nimport "fmt"\nfunc main(){fmt.Println(42)}',
 'ruby':'puts 42', 'php':'<?php echo "42\\n";', 'perl':'print "42\\n";'}
def case(expected='42',**kw):return {'input':'','expected_output':expected,'weight':1,**kw}
def scenarios(profile):
 if profile=='standard':
  for lang,code in PROGRAMS.items():yield lang,lang,code,[case()],1,['pass']
  yield 'unordered valid','python','print("2 1 2")',[case('1 2 2',comparison='unordered_tokens')],1,['pass']
  yield 'unordered multiplicity','python','print("1 1 2")',[case('1 2 2',comparison='unordered_tokens')],0,['wrong_output']
  yield 'numeric valid','python','print("3.141592")',[case('3.141593',comparison='numeric')],1,['pass']
  yield 'numeric invalid','python','print("NaN")',[case('3.141593',comparison='numeric')],0,['wrong_output']
  yield 'alternative output','python','print("b a")',[case('a b',accepted_outputs=['b a'],comparison='tokens')],1,['pass']
  yield 'weighted partial','python','print(42)',[case(weight=3),case('43',weight=7)],3,['pass','wrong_output']
  yield 'runtime failure','python','raise ValueError("fixed test")',[case()],0,['runtime_error']
  yield 'compile failure','c','int main( {',[case()],0,['compile_error']
 elif profile=='data-science':
  yield 'data science libraries','python','import numpy,pandas,scipy,sklearn,matplotlib,seaborn,statsmodels\nprint(numpy.mean([1,2,3]))',[case('2',comparison='numeric')],1,['pass']
 elif profile=='teaching-libraries':
  yield 'SQLite C','c','#include <sqlite3.h>\n#include <stdio.h>\nint main(){sqlite3 *db; if(sqlite3_open(":memory:",&db)!=SQLITE_OK)return 1;sqlite3_close(db);puts("42");return 0;}',[case()],1,['pass']
  yield 'Java teaching library','java','import com.google.gson.Gson; public class Main {public static void main(String[] args){System.out.println(new Gson().toJson(42));}}',[case()],1,['pass']
  yield 'PHP SQLite','php','<?php $db=new SQLite3(":memory:"); echo "42\\n";',[case()],1,['pass']
  yield 'Ruby JSON','ruby','require "json"; puts JSON.generate(42)',[case()],1,['pass']
  yield 'Perl JSON','perl','use JSON; print encode_json(42),"\\n";',[case()],1,['pass']
  yield 'Node lodash','javascript','console.log(require("lodash").sum([20,22]))',[case()],1,['pass']
def run(image,profile,scenario):
 label,lang,code,cases,weight,outcomes=scenario
 name='atlas-preview3-smoke-'+uuid.uuid4().hex
 mem='2048m' if profile=='data-science' else '1024m'
 argv=['docker','run','--pull=never','--rm','--init','-i','--name',name,'--network=none','--read-only','--cpus=1','--memory='+mem,'--memory-swap='+mem,'--pids-limit=64','--cap-drop=ALL','--security-opt=no-new-privileges','--user=10001:10001','--tmpfs=/tmp:rw,exec,nosuid,nodev,size=256m','--ulimit=nofile=64:64',image]
 payload=json.dumps(dict(language=lang,code=code,tests=cases))
 try:
  proc=subprocess.run(argv,input=payload,encoding='utf-8',capture_output=True,timeout=240 if profile=='data-science' else 90,check=False)
  # Only fixed trusted smoke-test programs are submitted by this script.
  # Preserve bounded diagnostics instead of hiding startup errors behind JSONDecodeError.
  diagnostic=dict(stdout_excerpt=proc.stdout[:2048],stderr_excerpt=proc.stderr[:2048])
  if proc.returncode: return dict(scenario=label,pass_=False,error='Docker exit '+str(proc.returncode),**diagnostic)
  try: result=json.loads(proc.stdout)
  except ValueError: return dict(scenario=label,pass_=False,error='Invalid judge JSON response',**diagnostic)
  expected=dict(status='compile_error' if outcomes==['compile_error'] else 'graded',comparison_protocol=3,outcomes=outcomes,passed_weight=weight,total_weight=sum(t['weight'] for t in cases),passed=outcomes.count('pass'),total=len(cases))
  return dict(scenario=label,pass_=result==expected,observed=result,expected=expected)
 except subprocess.TimeoutExpired:
  subprocess.run(['docker','rm','-f',name],capture_output=True,timeout=10,check=False)
  return dict(scenario=label,pass_=False,error='Docker timeout')
 except (OSError,ValueError) as exc:return dict(scenario=label,pass_=False,error=type(exc).__name__)
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--image',required=True);parser.add_argument('--profile',choices=['standard','data-science','teaching-libraries'],default='standard');parser.add_argument('--report',type=Path,required=True);args=parser.parse_args()
 if args.image.startswith('-') or any(c.isspace() for c in args.image):parser.error('Invalid image tag')
 rows=[]
 for scenario in scenarios(args.profile):
  row=run(args.image,args.profile,scenario);rows.append(row);print(('PASS' if row['pass_'] else 'FAIL')+': '+row['scenario'],flush=True)
  if not row['pass_']: print(json.dumps(row,ensure_ascii=True),flush=True)
 args.report.write_text(json.dumps({'profile':args.profile,'image':args.image,'results':rows},indent=2),encoding='utf-8')
 count=sum(r['pass_'] for r in rows);print(f'{count}/{len(rows)} passed; report: {args.report}');return int(not rows or count!=len(rows))
if __name__=='__main__':sys.exit(main())
