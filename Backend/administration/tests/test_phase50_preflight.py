import unittest
from pathlib import Path
from administration.phase48_inventory import expected_tables
from administration.phase50_preflight import assess, PROBES

class AppPreflight(unittest.TestCase):
    def run_stage(self, stage=26, names=None, invalid=0, flags=None, fail=None):
        seen=[]
        def probe(t,c):
            seen.append((t,c))
            if t==fail: raise RuntimeError('PRIVATE DSN')
        result=assess(stage,expected_tables(stage) if names is None else names,invalid,flags or {},probe)
        return result,seen
    def test_baseline_pass(self):
        r,s=self.run_stage(); self.assertEqual(r['status'],'PASS'); self.assertEqual(len(s),7)
    def test_all_stages(self):
        for stage in range(26,31):
            r,s=self.run_stage(stage); self.assertEqual(r['status'],'PASS'); self.assertEqual(len(s),sum(len(t) for k,t in PROBES.items() if k<=stage))
    def test_baseline_does_not_touch_pending(self):
        _,s=self.run_stage(); self.assertNotIn('EDU41_WAITLIST',[t for t,c in s]); self.assertNotIn('EDU47_REG_HOLD',[t for t,c in s])
    def test_wrong_stage(self):
        self.assertEqual(self.run_stage(26,expected_tables(27))[0]['status'],'REVIEW')
    def test_same_count_wrong_table(self):
        names=(expected_tables(26)-{'STUDENT'})|{'EXTRA'}; self.assertEqual(self.run_stage(names=names)[0]['status'],'REVIEW')
    def test_invalid_objects(self):
        for n in [1,-1,None,False]: self.assertEqual(self.run_stage(invalid=n)[0]['status'],'REVIEW')
    def test_enabled_missing(self):
        for f in ['registration','academic','holds']: self.assertEqual(self.run_stage(flags={f:True})[0]['status'],'REVIEW')
    def test_disabled_installed(self):
        self.assertEqual(self.run_stage(30)[0]['status'],'PASS')
    def test_enabled_installed(self):
        self.assertEqual(self.run_stage(30,flags=dict(registration=True,academic=True,holds=True))[0]['status'],'PASS')
    def test_probe_failure_redacted(self):
        r,s=self.run_stage(fail='STUDENT'); self.assertEqual(r['status'],'REVIEW'); self.assertNotIn('PRIVATE DSN',str(r)); self.assertEqual(len(s),7)
    def test_read_only_cli(self):
        source=(Path(__file__).resolve().parents[2]/'scripts/phase50_app_preflight.py').read_text(); self.assertIn("WHERE 1=0",source); self.assertIn("!= 'EDUSPHERE_APP'",source); self.assertNotIn('commit=True',source); self.assertIn('close_thread_connection()',source)
