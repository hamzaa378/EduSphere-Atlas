"""Offline static security/compatibility checks; these are NOT live Django tests."""
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]

class StudioRouteContractTests(unittest.TestCase):
    def test_runner_uses_existing_judge_and_explicit_auth_roles(self):
        text=(ROOT/'Backend/quiz/views.py').read_text()
        part=text.split('class StudioScratchRunView(',1)[1]
        for statement in ('LMSJWTAuthentication','IsStudent | IsInstructor | IsAdmin',
                          'PrincipalJudgeThrottle','run_custom_code(',
                          'CodingConfigurationError','JudgeUnavailable'):
            self.assertIn(statement,part)
        self.assertNotIn('subprocess.run(',part)
        self.assertNotIn('execute_sql(',part)
        self.assertNotIn('image=request.data',part)
    def test_route_is_in_quiz_namespace(self):
        url=(ROOT/'Backend/quiz/urls.py').read_text()
        self.assertIn('path("studio/run/", StudioScratchRunView.as_view()',url)
    def test_untrusted_code_is_executed_in_existing_network_disabled_container(self):
        source=(ROOT/'Backend/quiz/coding_judge.py').read_text()
        for constraint in ('--network=none','--read-only','--pids-limit=64','--cap-drop=ALL',
                           '--security-opt=no-new-privileges','--tmpfs=/tmp'):
            self.assertIn(constraint,source)

if __name__=='__main__':unittest.main()
