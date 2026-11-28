import importlib.util
from pathlib import Path
import unittest

WORKER = Path(__file__).resolve().parents[1] / 'judge' / 'worker.py'
spec = importlib.util.spec_from_file_location('edusphere_custom_worker', WORKER)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class CustomRunTests(unittest.TestCase):
    def test_python_custom_stdin(self):
        report = module.run_custom({'language':'python','code':'print(int(input())*2)', 'input':'8\n'})
        self.assertEqual((report['status'], report['stdout'].strip()), ('success','16'))
    def test_c_custom_stdin(self):
        report = module.run_custom({'language':'c','code':'#include <stdio.h>\nint main(){int a;scanf("%d",&a);printf("%d\\n",a+2);}', 'input':'5\n'})
        self.assertEqual((report['status'], report['stdout'].strip()), ('success','7'))
    def test_cpp_custom_stdin(self):
        report = module.run_custom({'language':'cpp','code':'#include <iostream>\nint main(){int n;std::cin>>n;std::cout<<n*n;}', 'input':'9\n'})
        self.assertEqual((report['status'], report['stdout'].strip()), ('success','81'))
    def test_compile_error(self):
        report = module.run_custom({'language':'cpp','code':'int main( {', 'input':''})
        self.assertEqual(report['status'],'compile_error')
        self.assertNotIn('int main',report['stdout'])
    def test_invalid_length(self):
        with self.assertRaises(ValueError):
            module.run_custom({'language':'python','code':'print(1)','input':'x'*4097})
