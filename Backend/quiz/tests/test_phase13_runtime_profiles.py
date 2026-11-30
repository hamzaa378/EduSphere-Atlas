"""Offline Phase 13 guards; must not start Docker or touch Oracle."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[2]
# Backend on sys.path for package import.
import sys
sys.path.insert(0,str(ROOT))
from quiz.coding_judge import CodingConfigurationError, JudgeUnavailable, select_scratch_runtime

class RuntimeProfileTests(unittest.TestCase):
    def setUp(self):
        self.config=SimpleNamespace(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_IMAGE='judge:baseline',
            QUIZ_JUDGE_DATA_SCIENCE_ENABLED=False,QUIZ_JUDGE_DATA_SCIENCE_IMAGE='judge:ds',
            QUIZ_JUDGE_LIBRARIES_ENABLED=False,QUIZ_JUDGE_LIBRARIES_IMAGE='judge:libs')
    def test_standard_always_uses_baseline_even_when_optional_is_enabled(self):
        self.config.QUIZ_JUDGE_DATA_SCIENCE_ENABLED=True
        self.config.QUIZ_JUDGE_LIBRARIES_ENABLED=True
        self.assertEqual(select_scratch_runtime('python',self.config,'standard'),('judge:baseline',False))
        self.assertEqual(select_scratch_runtime('cpp',self.config,'standard'),('judge:baseline',False))
    def test_disabled_optional_profiles_fail_closed(self):
        with self.assertRaises(JudgeUnavailable): select_scratch_runtime('python',self.config,'data-science')
        with self.assertRaises(JudgeUnavailable): select_scratch_runtime('java',self.config,'teaching-libraries')
    def test_optional_image_is_server_chosen(self):
        self.config.QUIZ_JUDGE_DATA_SCIENCE_ENABLED=True
        self.config.QUIZ_JUDGE_LIBRARIES_ENABLED=True
        self.assertEqual(select_scratch_runtime('python',self.config,'data-science'),('judge:ds',True))
        self.assertEqual(select_scratch_runtime('perl',self.config,'teaching-libraries'),('judge:libs',False))
    def test_reject_invalid_profiles_and_non_python_data_science(self):
        for value in ('anything',None if False else 'evil image',[],{},False,10):
            with self.assertRaises(CodingConfigurationError): select_scratch_runtime('python',self.config,value)
        with self.assertRaises(CodingConfigurationError): select_scratch_runtime('c',self.config,'data-science')
    def test_images_must_be_nonempty_and_no_whitespace(self):
        self.config.QUIZ_JUDGE_LIBRARIES_ENABLED=True
        self.config.QUIZ_JUDGE_LIBRARIES_IMAGE='bad image:latest'
        with self.assertRaises(JudgeUnavailable): select_scratch_runtime('ruby',self.config,'teaching-libraries')
    def test_original_judge_image_selection_untouched(self):
        from quiz.coding_judge import _select_judge_image
        self.assertEqual(_select_judge_image('java',self.config),('judge:baseline',False))

class OptionalImagePackagingTests(unittest.TestCase):
    def test_optional_profiles_inherit_worker(self):
        for name in ('Dockerfile.libraries','Dockerfile.datascience'):
            with self.subTest(name=name):
                source=(ROOT/'quiz/judge'/name).read_text()
                self.assertIn('ARG ATLAS_JUDGE_BASE=edusphere-quiz-judge:atlas-preview3',source)
                self.assertIn('FROM ${ATLAS_JUDGE_BASE}',source)
                self.assertIn('test -f /opt/edusphere/worker.py',source)
                self.assertIn('test -f /opt/edusphere/comparison.py',source)
                self.assertFalse(any(line.lstrip().upper().startswith(('COPY ','ADD ','ENTRYPOINT ')) for line in source.splitlines()))
                self.assertIn('USER 10001:10001',source)
    def test_native_smoke_retains_startup_diagnostics(self):
        from unittest.mock import patch
        import subprocess
        spec=importlib.util.spec_from_file_location('native_smoke',ROOT.parent/'scripts/test_judge_native.py')
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        scenario=next(mod.scenarios('teaching-libraries'))
        for rc, stdout, stderr, error in [(0,'','worker startup failed','Invalid judge JSON response'),(1,'','docker failure','Docker exit 1')]:
            with self.subTest(rc=rc),patch.object(mod.subprocess,'run',return_value=subprocess.CompletedProcess([],rc,stdout,stderr)):
                result=mod.run('test:image','teaching-libraries',scenario)
                self.assertFalse(result['pass_']);self.assertEqual(result['error'],error);self.assertEqual(result['stderr_excerpt'],stderr)

if __name__=='__main__':unittest.main()
