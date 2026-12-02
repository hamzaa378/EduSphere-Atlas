"""Offline backend gate, isolated subprocesses to avoid fixture module pollution."""
import os,sys,subprocess,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPECS=[('collaboration/tests', 'test_*.py'), ('quiz/tests','test_preview4d_coding.py'), ('quiz/tests','test_phase5_quiz_reference.py'), ('quiz/tests','test_preview4c_authoring.py'), ('quiz/tests','test_preview3_comparison.py'), ('quiz/tests','test_preview2_authoring.py'), ('quiz/tests','test_preview2_mixed_forms.py'), ('quiz/tests','test_phase11_question_pool.py'), ('academic_suite/tests', 'test_*.py'), ('quiz/tests', 'test_phase37_official_forms.py'), ('quiz/tests', 'test_phase54_readiness.py'), ('quiz/tests', 'test_phase22_readiness.py'), ('quiz/tests', 'test_phase30_scoring_audit.py'), ('administration/tests', 'test_*.py'), ('assignments/tests', 'test_phase2_rubrics.py'), ('assignments/tests', 'test_preview4b*.py'), ('assignments/tests', 'test_phase36*.py'), ('assignments/tests', 'test_phase52*.py'), ('assignments/tests', 'test_atlas_major_release.py'), ('security_tests', 'test_phase2*.py'), ('security_tests', 'test_phase66_connection.py'), ('security_tests', 'test_phase67_identity.py'), ('security_tests', 'test_preview6a_transport.py'), ('security_tests', 'test_preview6_consolidated.py'), ('security_tests', 'test_preview7a_quiz.py'), ('security_tests', 'test_preview7b_grading.py'), ('security_tests', 'test_rc1a_identity.py'), ('security_tests', 'test_rc1b_assignment_review.py'), ('quiz/tests', 'test_phase66_judge_protocol.py'), ('quiz/tests', 'test_rc1c_isolated_judge.py'), ('quiz/tests', 'test_rc1d_structured.py'), ('quiz/tests', 'test_rc1e_metadata.py'), ('quiz/tests', 'test_phase13_runtime_profiles.py'), ('attendance/tests', 'test_*.py'), ('insights/tests', 'test_phase55_tasks.py'), ('insights/tests', 'test_phase3_insights.py'), ('insights/tests', 'test_phase4_recommendations.py'), ('insights/tests','test_preview6b.py'), ('insights/tests','test_preview5c.py'), ('insights/tests','test_preview7e.py'), ('insights/tests','test_phase6_trends.py'), ('insights/tests','test_phase7_topic_visibility.py'), ('insights/tests','test_phase10_topic_trajectory.py'), ('insights/tests', 'test_phase64_productivity.py'), ('insights/tests', 'test_phase67_bookmarks.py'), ('insights/tests', 'test_phase71*.py'), ('learning/tests', 'test_*.py')]
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
for key in ('EDU41_REGISTRATION_ENABLED','EDU45_ACADEMIC_ENABLED','EDU47_HOLDS_ENABLED','EDU67_PERSISTENCE_ENABLED','EDU69_INSTITUTIONAL_ENABLED','EDU73_GRADE_GOVERNANCE_ENABLED','EDU75_FINAL_WORKFLOWS_ENABLED'): env[key]='1'
env['EDU65_TRANSFER_WRITES_ENABLED']='0'
count=0; failed=[]
for d,p in SPECS+[(None,None)]:
 cmd=[sys.executable,'-m','unittest','discover','-s',d,'-p',p,'-q'] if d else [sys.executable,'quiz/tests/test_answer_key_security.py']
 result=subprocess.run(cmd,cwd=ROOT/'Backend',env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 print(d,p,result.stdout,flush=True)
 match=re.search(r'Ran (\d+) tests?',result.stdout);count+=int(match[1]) if match else 0
 if result.returncode:failed.append((d,p))
print('Backend executions:',count,'failed groups:',failed)
sys.exit(bool(failed))
