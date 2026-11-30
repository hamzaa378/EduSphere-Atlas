"""Runs ONLY inside the Docker judge container. Do not execute in Django!"""
import json
import base64
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).parent))
from project_bundle import unpack
from comparison import validate_comparison

MAX_IO_BYTES = 32768
DATA_SCIENCE = os.environ.get("EDUSPHERE_DS_IMAGE") == "1"
# Only trusted Docker image metadata controls this; student payload has no flag.
TEACHING_LIBRARIES = os.environ.get("EDUSPHERE_LIBRARY_MODE") == "1"
# Same catalog as the Django validator, copied to the immutable judge image.
CATALOG = json.loads((Path(__file__).with_name('languages.json')).read_text(encoding='utf-8'))
SUPPORTED_LANGUAGES = tuple(item['code'] for item in CATALOG)


def _limit_runtime(address_limit=True):
    resource.setrlimit(resource.RLIMIT_CPU, (14, 15) if DATA_SCIENCE else (3, 4))
    if address_limit and not DATA_SCIENCE:
        resource.setrlimit(resource.RLIMIT_AS, (320 * 1024 * 1024, 320 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (512 * 1024, 512 * 1024) if DATA_SCIENCE else (MAX_IO_BYTES, MAX_IO_BYTES))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _exec(command, cwd, inp=None, timeout=2, runtime=True,
          address_limit=True, env=None, capture_stderr=False):
    """Execute trusted argv only; keep each stream bounded.

    `reason` distinguishes a student's nonzero exit from judge failures.
    The latter must never become a zero-grade compilation result.
    """
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            result = subprocess.run(
                command, cwd=cwd, input=inp, stdout=out, stderr=err,
                timeout=timeout, env=env,
                preexec_fn=(lambda: _limit_runtime(address_limit)) if runtime else None,
                check=False,
            )
            out.seek(0)
            data = out.read(MAX_IO_BYTES + 1)
            err.seek(0)
            diagnostics = err.read(4097).decode('utf-8', 'replace')[:4096]
            reason = 'output_limit' if len(data) > MAX_IO_BYTES or (len(data) == MAX_IO_BYTES and result.returncode != 0) else ''
            result_tuple = (result.returncode, data[:MAX_IO_BYTES], reason)
        except subprocess.TimeoutExpired:
            result_tuple = (-1, b'', 'time_limit')
            diagnostics = 'Execution exceeded the time limit.'
        except OSError:
            result_tuple = (-1, b'', 'execution_error')
            diagnostics = 'Program could not be started.'
    return (*result_tuple, diagnostics) if capture_stderr else result_tuple


def _program_commands(lang, source, workdir):
    """One trusted compiler/runtime catalog for custom runs AND final grading."""
    output = workdir / 'program'
    if lang == 'python':
        return ([sys.executable, '-I', '-c',
                 'import sys,runpy;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name="__main__")',
                 str(workdir), str(source)], None, None, 0)
    if lang == 'javascript':
        return ['node', '--max-old-space-size=128', str(source)], None, None, 0
    if lang == 'typescript':
        # Typescript compiles to CommonJS in the disposable no-network sandbox.
        # No npm scripts, package installs or student-supplied compiler arguments.
        sources=[str(source)]+[str(p) for p in sorted(workdir.glob('*.ts')) if p!=source]
        shim=workdir/'node_shims.d.ts'
        shim.write_text('declare const require: any; declare const process: any; declare const Buffer: any;\n',encoding='utf-8')
        return (['node','--max-old-space-size=128',str(workdir/'main.js')],
                ['tsc','--target','ES2020','--module','commonjs','--strict','--skipLibCheck',
                 '--noEmitOnError','--outDir',str(workdir),str(shim),*sources],None,20)
    if lang == 'ruby':
        return (['ruby', str(source)] if TEACHING_LIBRARIES else ['ruby', '--disable-gems', str(source)]), None, None, 0
    if lang == 'php':
        return (['php', str(source)] if TEACHING_LIBRARIES else ['php', '-n', str(source)]), None, None, 0
    if lang == 'perl':
        return ['perl', '-w', str(source)], None, None, 0
    if lang == 'java':
        sources = [str(source)] + [str(p) for p in sorted(workdir.glob('*.java')) if p != source]
        classpath=str(workdir)+(':/usr/share/java/*' if TEACHING_LIBRARIES else '')
        return (['java', '-Xmx128m', '-XX:ActiveProcessorCount=1', '-cp', classpath, 'Main'],
                ['javac', '-encoding', 'UTF-8', '-cp', classpath, '-d', str(workdir), *sources], None, 12)
    if lang == 'go':
        environment = dict(os.environ, GOCACHE=str(workdir / '.gocache'),
                           GOPATH=str(workdir / '.gopath'), GOTOOLCHAIN='local',
                           GO111MODULE='off')
        sources = [str(source)] + [str(p) for p in sorted(workdir.glob('*.go')) if p != source]
        return ([str(output)], ['go', 'build', '-o', str(output), *sources],
                environment, 35)
    if lang in ('c', 'cpp'):
        compiler = 'gcc' if lang == 'c' else 'g++'
        standard = '-std=c11' if lang == 'c' else '-std=c++17'
        extension = '.c' if lang == 'c' else '.cpp'
        sources = [str(source)] + [str(p) for p in sorted(workdir.glob('*' + extension)) if p != source]
        compile_cmd = [compiler, standard, '-O0', '-pipe', *sources, '-o', str(output)]
        if TEACHING_LIBRARIES:
            compile_cmd.extend(['-lsqlite3', '-lz'])
        if lang == 'c':
            compile_cmd.append('-lm')
        return [str(output)], compile_cmd, None, 12
    raise ValueError('Unsupported language')


def _compile(command, workdir, environment, timeout):
    """A compiler timeout/launch failure is NOT a student compile error."""
    rc, _out, reason, stderr = _exec(command, workdir, timeout=timeout,
                                     runtime=False, env=environment,
                                     capture_stderr=True)
    if reason:
        raise RuntimeError('Judge compiler failed: ' + reason)
    return rc, stderr

def _normalize(text):
    return text.replace("\r\n", "\n").rstrip("\n")


def output_matches(actual, case):
    candidates = [case['expected_output'], *case.get('accepted_outputs', [])]
    if case.get('comparison', 'exact') == 'tokens':
        return any(actual.split() == expected.split() for expected in candidates)
    if case.get('comparison') in ('numeric','unordered_tokens'):
        from comparison import advanced_matches
        return any(advanced_matches(actual, expected, case) for expected in candidates)
    return any(_normalize(actual) == _normalize(expected) for expected in candidates)


def run_custom(payload):
    lang, code, inp = payload.get('language'), payload.get('code'), payload.get('input')
    if lang not in SUPPORTED_LANGUAGES or not isinstance(code, str) or not isinstance(inp, str):
        raise ValueError('Invalid custom run payload')
    if len(code.encode('utf-8')) > 40000 or len(inp.encode('utf-8')) > 4096:
        raise ValueError('Custom run exceeds limit')
    project = unpack(lang, code)
    with tempfile.TemporaryDirectory(dir='/tmp') as workdir:
        workdir = Path(workdir)
        filename = next(item['source'] for item in CATALOG if item['code'] == lang)
        source = workdir / filename
        source.write_text(project['main'], encoding='utf-8')
        for name, contents in project['files'].items():
            (workdir / name).write_text(contents, encoding='utf-8')
        command, compile_cmd, environment, timeout = _program_commands(lang, source, workdir)
        if compile_cmd:
            try:
                code_rc, diagnostics = _compile(compile_cmd, workdir, environment, timeout)
            except RuntimeError as exc:
                raise RuntimeError('Judge compiler infrastructure failed.') from exc
            if code_rc != 0:
                return {'status': 'compile_error', 'stdout': '',
                        'stderr': diagnostics, 'exit_code': code_rc}
        rc, out, reason, diagnostics = _exec(command, workdir, inp=inp.encode('utf-8'),
                                            timeout=14 if DATA_SCIENCE and lang=='python' else 3,
                                            address_limit=lang not in ('java', 'javascript', 'typescript', 'go'),
                                            capture_stderr=True)
        result = {'stderr': diagnostics, 'status': reason or ('success' if rc == 0 else 'runtime_error'),
                  'stdout': out.decode('utf-8', 'replace'), 'exit_code': rc}
        if DATA_SCIENCE and lang == 'python' and result['status'] == 'success':
            # Only a PNG explicitly saved as plot.png is surfaced. Never return filesystem paths.
            png = workdir / 'plot.png'
            if png.is_file() and 8 <= png.stat().st_size <= 512 * 1024:
                raw = png.read_bytes()
                if raw.startswith(b'\x89PNG\r\n\x1a\n'):
                    result['plot_png_b64'] = base64.b64encode(raw).decode('ascii')
        return result

def run_debug(payload):
    """Bounded replay trace for Python source only, inside the Docker judge."""
    lang, code, inp = payload.get('language'),payload.get('code'),payload.get('input')
    if lang!='python' or not isinstance(code,str) or not isinstance(inp,str):
        raise ValueError('Trace replay currently supports Python only.')
    if len(code.encode('utf-8'))>40000 or len(inp.encode('utf-8'))>4096:
        raise ValueError('Debug request exceeds bounds.')
    breakpoints=payload.get('breakpoints',{})
    if not isinstance(breakpoints,dict) or len(breakpoints)>6:
        raise ValueError('Invalid debug breakpoints.')
    for key,lines in breakpoints.items():
        if (not isinstance(key,str) or not __import__('re').fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,38}\.py',key)
            or not isinstance(lines,list) or len(lines)>20
            or any(type(n)!=int or not 1<=n<=5000 for n in lines)):
            raise ValueError('Invalid breakpoint location.')
    project=unpack(lang,code)
    with tempfile.TemporaryDirectory(dir='/tmp') as dirname:
        wd=Path(dirname)
        source=wd/'main.py'
        source.write_text(project['main'],encoding='utf-8')
        for filename,contents in project['files'].items():
            (wd/filename).write_text(contents,encoding='utf-8')
        tracepath=wd/'trace.json'
        command=[sys.executable,'-I',str(Path('/opt/edusphere/debug_trace.py') if Path('/opt/edusphere/debug_trace.py').exists() else Path(__file__).with_name('debug_trace.py')),str(wd),
                 str(source),json.dumps(breakpoints),str(tracepath)]
        rc,out,reason,diagnostics=_exec(command,wd,inp=inp.encode('utf-8'),
                                        timeout=3,address_limit=True,capture_stderr=True)
        events=[]
        if tracepath.exists() and tracepath.stat().st_size<=32768:
            events=json.loads(tracepath.read_text(encoding='utf-8'))
            if not isinstance(events,list) or len(events)>120:
                raise RuntimeError('Invalid debug trace report.')
        if reason=='execution_error':
            raise RuntimeError('Judge could not launch tracer.')
        return {'status':reason or ('success' if rc==0 else 'runtime_error'),
                'stdout':out.decode('utf-8','replace'), 'stderr':diagnostics,
                'exit_code':rc,'trace':events,'trace_truncated':len(events)>=80,
                'debug_mode':'python_trace_replay'}


def grade(payload):
    lang, code, tests = payload.get('language'), payload.get('code'), payload.get('tests')
    if lang not in SUPPORTED_LANGUAGES or not isinstance(code, str) or not isinstance(tests, list):
        raise ValueError('Invalid judge payload')
    if len(code.encode('utf-8')) > 40000 or not 1 <= len(tests) <= 20:
        raise ValueError('Judge payload exceeds limits')
    if any(not isinstance(t, dict) or not isinstance(t.get('input'), str) or
           not isinstance(t.get('expected_output'), str) or
           len(t['input'].encode('utf-8')) > 4096 or
           len(t['expected_output'].encode('utf-8')) > 32768 or
           not isinstance(t.get('accepted_outputs',[]),list) or len(t.get('accepted_outputs',[]))>8 or
           any(not isinstance(x,str) or len(x.encode('utf-8'))>32768 for x in t.get('accepted_outputs',[])) or
           type(t.get('weight')) is not int or not 1 <= t['weight'] <= 100
           for t in tests):
        raise ValueError('Invalid test cases')
    for case in tests:
        validate_comparison(case)

    project = unpack(lang, code)
    with tempfile.TemporaryDirectory(dir='/tmp') as wd:
        wd = Path(wd)
        filename = next(item['source'] for item in CATALOG if item['code'] == lang)
        source = wd / filename
        source.write_text(project['main'], encoding='utf-8')
        for name, contents in project['files'].items():
            (wd / name).write_text(contents, encoding='utf-8')
        command, compile_cmd, environment, timeout = _program_commands(lang, source, wd)
        if compile_cmd:
            # A syntax error is gradable; an infrastructure failure is retryable.
            rc, _stderr = _compile(compile_cmd, wd, environment, timeout)
            if rc != 0:
                return {'status': 'compile_error', 'comparison_protocol':3, 'outcomes':['compile_error']*len(tests), 'passed_weight': 0,
                        'total_weight': sum(t['weight'] for t in tests),
                        'passed': 0, 'total': len(tests)}

        passed_weight = passed = 0
        outcomes = []
        for case in tests:
            rc, stdout, reason = _exec(command, wd, inp=case['input'].encode('utf-8'),
                                       timeout=14 if DATA_SCIENCE and lang=='python' else 3,
                                       address_limit=lang not in ('java','javascript','typescript','go'))
            if reason == 'execution_error':
                raise RuntimeError('Judge runtime could not start.')
            match = (rc == 0 and not reason and
                     output_matches(stdout.decode('utf-8', 'replace'), case))
            outcomes.append('pass' if match else reason or ('runtime_error' if rc != 0 else 'wrong_output'))
            if match:
                passed += 1
                passed_weight += case['weight']
        return {'status': 'graded', 'comparison_protocol':3, 'outcomes':outcomes, 'passed_weight': passed_weight,
                'total_weight': sum(t['weight'] for t in tests),
                'passed': passed, 'total': len(tests)}


if __name__ == "__main__":
    try:
        payload = json.loads(sys.stdin.read(200000))
        result = (run_debug(payload) if payload.get('mode')=='debug'
                  else run_custom(payload) if payload.get('mode')=='custom'
                  else grade(payload))
        print(json.dumps(result, separators=(",", ":")))
    except Exception as exc:
        # Never print student code or hidden expected values to host logs.
        print("judge error", file=sys.stderr)
        sys.exit(1)
