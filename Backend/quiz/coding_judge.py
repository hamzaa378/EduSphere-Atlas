"""Safe quiz programming grader client. Student code is NEVER executed by Django.

Requires the separately built, locked-down Docker judge image. This module
validates all data before passing it to the sandbox and rejects unavailable
judge infrastructure rather than silently awarding zero marks.
"""
import json
from pathlib import Path
import shutil
import subprocess
import uuid
import time
from quiz.rc3c_source_validation import strict_unpack as unpack
from quiz.bounded_transport import bounded_run
from quiz.structured_assessment import normalize_structured, prepare_answer, canonical
from quiz.verdict_summary import attach_verdict_counts
from quiz.judge.comparison import validate_comparison, advanced_matches
from decimal import Decimal, ROUND_HALF_UP

# Central trusted language catalog. Student payloads never supply commands or packages.
LANGUAGE_CATALOG = json.loads((Path(__file__).parent / 'judge' / 'languages.json').read_text(encoding='utf-8'))
LANGUAGES = tuple(item['code'] for item in LANGUAGE_CATALOG)
MAX_CODE_CHARS = 40000
MAX_CONFIG_BYTES = 128000
MAX_TESTS = 20
MAX_INPUT_CHARS = 4096
MAX_OUTPUT_CHARS = 8192


def _select_judge_image(language, settings):
    """Never use a client-controlled image; DS is an explicit operator setting."""
    ds = (language == 'python' and bool(getattr(settings, 'QUIZ_JUDGE_DATA_SCIENCE_ENABLED', False)))
    image = (getattr(settings, 'QUIZ_JUDGE_DATA_SCIENCE_IMAGE', 'edusphere-quiz-judge:phase11-ds')
             if ds else getattr(settings, 'QUIZ_JUDGE_IMAGE', 'edusphere-quiz-judge:phase10'))
    if not isinstance(image, str) or not image or image.startswith("-") or any(c.isspace() for c in image):
        raise JudgeUnavailable('Invalid trusted Docker image configuration.')
    return image, ds


class CodingConfigurationError(ValueError):
    pass


class JudgeUnavailable(RuntimeError):
    pass


def _utf8_size(value):
    try:
        return len(value.encode('utf-8'))
    except UnicodeError as exc:
        raise CodingConfigurationError('Text must contain valid UTF-8 characters.') from exc


def _strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate JSON field')
            result[key] = value
        return result
    def nonfinite(_value):
        raise ValueError('Nonfinite JSON constant')
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=nonfinite)


def _docker_command(image, ds, name):
    # All profiles share the same restrictions; no client-provided argv or mounts.
    memory = '2048m' if ds else '1024m'
    return ['docker', 'run', '--pull=never', '--rm', '--init', '-i', '--name', name,
            '--network=none', '--read-only', '--cpus=1', '--memory='+memory,
            '--memory-swap='+memory, '--pids-limit=64', '--cap-drop=ALL',
            '--security-opt=no-new-privileges', '--user=10001:10001',
            '--tmpfs=/tmp:rw,exec,nosuid,nodev,size=256m', '--ulimit=nofile=64:64', image]


def _cleanup_container(name):
    try:
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=6, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def _run_sandbox_unlimited(image, ds, payload, timeout, *, max_response):
    name = 'edusphere-judge-' + uuid.uuid4().hex
    try:
        # Windows default console encodings must never corrupt Unicode test inputs.
        proc = bounded_run(_docker_command(image, ds, name),
                              input=json.dumps(payload, ensure_ascii=False, separators=(',', ':')),
                              encoding='utf-8', errors='strict', capture_output=True,
                              timeout=timeout, check=False, max_response=max_response)
    except subprocess.TimeoutExpired as exc:
        _cleanup_container(name)
        raise JudgeUnavailable('Coding judge exceeded its total timeout.') from exc
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        _cleanup_container(name)
        raise JudgeUnavailable('Coding judge could not be launched or decoded.') from exc
    if proc.returncode:
        _cleanup_container(name)
        raise JudgeUnavailable('Coding judge failed or exhausted resources.')
    try:
        if not isinstance(proc.stdout, str) or len(proc.stdout) > max_response:
            raise ValueError('Oversized judge response')
        report = _strict_json(proc.stdout)
        if not isinstance(report, dict):
            raise ValueError('Expected JSON object')
        return report
    except (ValueError, TypeError, RecursionError) as exc:
        _cleanup_container(name)
        raise JudgeUnavailable('Coding judge returned an invalid result.') from exc


def _run_sandbox(image, ds, payload, timeout, *, max_response):
    from core.judge_capacity import sandbox_slot, CapacityUnavailable
    try:
        with sandbox_slot(timeout):
            return _run_sandbox_unlimited(image, ds, payload, timeout, max_response=max_response)
    except CapacityUnavailable as exc:
        raise JudgeUnavailable(str(exc)) from exc


def _matches_output(actual, case):
    # Match the existing protocol-3 worker semantics without importing its
    # Linux-only execution machinery. Expected outputs remain on the host.
    candidates = [case['expected_output'], *case.get('accepted_outputs', [])]
    mode = case.get('comparison', 'exact')
    if mode == 'tokens':
        return any(actual.split() == expected.split() for expected in candidates)
    if mode in ('numeric', 'unordered_tokens'):
        return any(advanced_matches(actual, expected, case) for expected in candidates)
    def normalize(value):
        return value.replace('\r\n', '\n').rstrip('\n')
    return any(normalize(actual) == normalize(expected) for expected in candidates)


def _isolated_grade(image, ds, answer, tests, *, structured=False):
    """One fresh sandbox per case. Never transmit expected outputs or weights.

    Fail closed on transport or infrastructure errors, with no legacy fallback.
    A shared wall-clock dispatch budget avoids N times the normal judge timeout.
    """
    deadline = time.monotonic() + (240 if ds else 90)
    outcomes = []
    for case in tests:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise JudgeUnavailable('Isolated grading exceeded its total timeout.')
        report = _run_sandbox(image, ds, {'mode': 'custom', 'language': answer['language'],
                                        'code': answer['code'], 'input': case['input']},
                              remaining, max_response=1200000)
        status, output, exit_code = report.get('status'), report.get('stdout'), report.get('exit_code')
        stderr = report.get('stderr')
        if (status not in ('success', 'compile_error', 'runtime_error', 'time_limit', 'output_limit')
            or not isinstance(output, str) or len(output) > 32768
            or not isinstance(stderr, str) or len(stderr) > 4096
            or type(exit_code) is not int
            or (status == 'success' and exit_code != 0)
            or (status in ('runtime_error', 'compile_error') and exit_code == 0)
            or (status == 'compile_error' and output != '')):
            raise JudgeUnavailable('Invalid isolated judge response.')
        if status == 'compile_error':
            # A later, inconsistent compilation failure cannot erase valid work.
            if outcomes:
                raise JudgeUnavailable('Compilation result changed during isolated grading.')
            outcomes = ['compile_error'] * len(tests)
            break
        if structured and status == 'success':
            try:
                output = canonical(_strict_json(output))
                if len(output.encode('utf-8')) > 8192: raise ValueError('Oversized result')
            except (ValueError, TypeError, RecursionError, UnicodeError):
                outcomes.append('wrong_output')
                continue
        outcomes.append(('pass' if _matches_output(output, case) else 'wrong_output')
                        if status == 'success' else status)
    return {'status': 'compile_error' if all(x == 'compile_error' for x in outcomes) else 'graded',
            'comparison_protocol': 3, 'outcomes': outcomes,
            'passed_weight': sum(t['weight'] for t, x in zip(tests, outcomes) if x == 'pass'),
            'total_weight': sum(t['weight'] for t in tests),
            'passed': outcomes.count('pass'), 'total': len(tests)}


def _possible_weight(weights, count, target):
    # Legacy aggregate-only reports must correspond to some actual subset.
    # <=20 tests, <=2000 total weight; bitsets bound the work.
    reachable = [0] * (count + 1)
    reachable[0] = 1
    for weight in weights:
        for n in range(count, 0, -1):
            reachable[n] |= reachable[n-1] << weight
    return bool((reachable[count] >> target) & 1)


def validate_config(value):
    if not isinstance(value, dict):
        raise CodingConfigurationError("Coding configuration must be an object.")
    allowed = value.get("languages")
    if not isinstance(allowed, list) or not allowed or any(type(x) is not str for x in allowed) or len(set(allowed)) != len(allowed):
        raise CodingConfigurationError("Select distinct programming languages.")
    if any(x not in LANGUAGES for x in allowed):
        raise CodingConfigurationError("Unsupported language. Choose from: " + ", ".join(LANGUAGES))
    tests = value.get("tests")
    if not isinstance(tests, list) or not (1 <= len(tests) <= MAX_TESTS):
        raise CodingConfigurationError("Provide between 1 and 20 test cases.")
    cleaned = []
    for index, case in enumerate(tests, start=1):
        if not isinstance(case, dict):
            raise CodingConfigurationError(f"Test {index} must be an object.")
        inp, expected = case.get("input"), case.get("expected_output")
        if not isinstance(inp, str) or _utf8_size(inp) > MAX_INPUT_CHARS:
            raise CodingConfigurationError(f"Test {index}: input must be UTF-8 text up to 4096 bytes.")
        if not isinstance(expected, str) or len(expected) > MAX_OUTPUT_CHARS or _utf8_size(expected) > 32768:
            raise CodingConfigurationError(f"Test {index}: output must be text up to 8192 characters.")
        weight = case.get("weight", 1)
        if type(weight) is not int or not (1 <= weight <= 100):
            raise CodingConfigurationError(f"Test {index}: weight must be 1–100.")
        if type(case.get("hidden", True)) is not bool:
            raise CodingConfigurationError(f"Test {index}: hidden must be boolean.")
        alternatives = case.get('accepted_outputs', [])
        if (not isinstance(alternatives,list) or len(alternatives)>8 or
                any(not isinstance(x,str) or (len(x)>MAX_OUTPUT_CHARS or _utf8_size(x)>32768) for x in alternatives)):
            raise CodingConfigurationError(f'Test {index}: provide at most eight alternative outputs.')
        try:
            comparison = validate_comparison(case)
        except ValueError as exc:
            raise CodingConfigurationError(f'Test {index}: {exc}') from exc
        row = {"input": inp, "expected_output": expected, "weight": weight, "hidden": case.get("hidden", True)}
        if alternatives: row['accepted_outputs'] = alternatives
        row.update(comparison)
        cleaned.append(row)
    normalized = {"languages": [x for x in LANGUAGES if x in allowed], "tests": cleaned}
    try:
        normalized = normalize_structured(value, normalized)
    except ValueError as exc:
        raise CodingConfigurationError(str(exc)) from exc
    encoded = json.dumps(normalized, ensure_ascii=False, separators=(",", ":"))
    try:
        encoded_size = len(encoded.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise CodingConfigurationError("Coding test configuration contains invalid Unicode.") from exc
    if encoded_size > MAX_CONFIG_BYTES:
        raise CodingConfigurationError("Coding test configuration exceeds 128 KB.")
    return normalized


def parse_config(raw):
    if not raw:
        raise CodingConfigurationError("Instructor has not configured coding test cases.")
    try:
        data = _strict_json(str(raw))
    except (TypeError, ValueError, RecursionError) as exc:
        raise CodingConfigurationError("Stored coding configuration is invalid.") from exc
    return validate_config(data)


def validate_submission(value, languages):
    if not isinstance(value, dict):
        raise CodingConfigurationError("Coding answer must contain language and code.")
    language, code = value.get("language"), value.get("code")
    if language not in LANGUAGES or language not in languages:
        raise CodingConfigurationError("This programming language is not enabled for the question.")
    try:
        unpack(language, code)
    except ValueError as exc:
        raise CodingConfigurationError(str(exc)) from exc
    return {"language": language, "code": code}


def evaluate_code(raw_config, raw_answer, max_marks, *, instructor_diagnostics=None):
    """Return (Decimal marks, fully_correct, safe note) or raise on infrastructure errors.

    The Docker image is a trusted *configuration*, not supplied by students.
    No keys, secrets, Oracle connection info, or project files are mounted.
    """
    # Only the authorized reference-check service supplies this private sink.
    # Never include test-level outcomes in the ordinary student grading note.
    if instructor_diagnostics is not None:
        instructor_diagnostics.clear()
    config = parse_config(raw_config)
    if config.get('assessment_mode','console') != 'console':
        from django.conf import settings as assessment_settings
        if not getattr(assessment_settings,'QUIZ_JUDGE_STRUCTURED_ASSESSMENTS',False):
            raise JudgeUnavailable('Structured assessment mode requires native acceptance and operator activation.')
    try:
        if not isinstance(raw_answer,str) or _utf8_size(raw_answer)>260000:
            raise ValueError("Invalid stored answer size")
        answer = _strict_json(raw_answer)
    except (TypeError, ValueError, RecursionError):
        return Decimal("0"), False, "Invalid coding submission."
    try:
        answer = validate_submission(answer, config["languages"])
    except CodingConfigurationError as exc:
        return Decimal("0"), False, str(exc)[:200]
    if not answer["code"].strip():
        return Decimal("0"), False, "No code submitted."

    try:
        from django.conf import settings
        enabled = bool(getattr(settings, "QUIZ_JUDGE_ENABLED", False))
        isolated = bool(getattr(settings, "QUIZ_JUDGE_ISOLATED_CASES", False))
        structured_enabled = bool(getattr(settings, "QUIZ_JUDGE_STRUCTURED_ASSESSMENTS", False))
        image, ds = _select_judge_image(answer['language'], settings)
        if ds: isolated = bool(getattr(settings, 'QUIZ_JUDGE_ISOLATED_DATA_SCIENCE_CASES', False))
    except ImportError:
        structured_enabled = False
        enabled, image, ds, isolated = False, "edusphere-quiz-judge:phase7", False, False
    if not enabled or not shutil.which("docker"):
        raise JudgeUnavailable("Coding judge is not enabled or Docker is unavailable.")
    if not isinstance(image, str) or not image or image.startswith("-") or any(c.isspace() for c in image):
        raise JudgeUnavailable("Invalid trusted Docker judge image configuration.")
    try:
        max_marks = Decimal(str(max_marks))
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise CodingConfigurationError("Invalid maximum marks for coding question.") from exc
    if not max_marks.is_finite() or max_marks < 0 or max_marks > Decimal('999999.99'):
        raise CodingConfigurationError("Invalid maximum marks for coding question.")
    structured = config.get('assessment_mode', 'console') != 'console'
    if structured:
        if not structured_enabled:
            raise JudgeUnavailable('Structured assessment mode requires native acceptance and operator activation.')
        image, ds = select_scratch_runtime(answer['language'], settings, 'standard')
        try:
            answer = prepare_answer(config, answer)
        except ValueError:
            return Decimal('0'), False, 'Invalid structured submission or function signature.'
    if isolated or structured:
        report = _isolated_grade(image, ds, answer, config['tests'], structured=structured)
    else:
        report = _run_sandbox(image, ds, {'language': answer['language'], 'code': answer['code'],
                                          'tests': config['tests']},
                              240 if ds else 90, max_response=8192)
    try:
        status = report['status']
        passed_weight,total_weight,passed,count=(report[k] for k in ('passed_weight','total_weight','passed','total'))
        if any(type(v) is not int for v in (passed_weight,total_weight,passed,count)):
            raise ValueError('Non-integer judge result')
    except (KeyError, TypeError, ValueError) as exc:
        raise JudgeUnavailable('Coding judge returned an invalid result.') from exc
    protocol = report.get('comparison_protocol')
    if protocol is not None and (type(protocol) is not int or protocol not in (2,3)):
        raise JudgeUnavailable('Unsupported coding judge comparison protocol.')
    advanced = any(t.get('comparison') in ('numeric','unordered_tokens') for t in config['tests'])
    alternative = any(t.get('accepted_outputs') or t.get('comparison') == 'tokens' for t in config['tests'])
    if (advanced and protocol != 3) or (alternative and protocol not in (2,3)):
        raise JudgeUnavailable('Rebuild the selected Atlas judge image to support the configured output comparison.')
    expected_weight = sum(x["weight"] for x in config["tests"])
    if (status not in ("graded", "compile_error") or total_weight != expected_weight
        or not (0 <= passed_weight <= total_weight) or count != len(config["tests"])
        or not (0 <= passed <= count)
        or (passed == 0) != (passed_weight == 0)
        or (passed == count) != (passed_weight == total_weight)
        or (status == 'compile_error' and (passed != 0 or passed_weight != 0))):
        raise JudgeUnavailable("Coding judge result failed validation.")
    if protocol != 3 and not _possible_weight([t['weight'] for t in config['tests']], passed, passed_weight):
        raise JudgeUnavailable('Coding judge aggregate weight is inconsistent.')
    if protocol == 3:
        outcomes = report.get('outcomes')
        allowed = ('pass','wrong_output','runtime_error','time_limit','output_limit','compile_error')
        if (not isinstance(outcomes,list) or len(outcomes)!=count or any(x not in allowed for x in outcomes)
            or sum(x=='pass' for x in outcomes)!=passed
            or sum(t['weight'] for t,x in zip(config['tests'],outcomes) if x=='pass')!=passed_weight
            or (status=='compile_error') != all(x=='compile_error' for x in outcomes)
            or (status=='graded' and 'compile_error' in outcomes)):
            raise JudgeUnavailable('Coding judge diagnostic report failed validation.')
    if protocol == 3 and instructor_diagnostics is not None:
        instructor_diagnostics.extend(
            {'case_number': i, 'hidden': test['hidden'], 'weight': test['weight'],
             'outcome': outcome, 'earned_weight': test['weight'] if outcome == 'pass' else 0}
            for i, (test, outcome) in enumerate(zip(config['tests'], outcomes), 1)
        )
    awarded = (max_marks * Decimal(passed_weight) / Decimal(total_weight)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    if status == "compile_error":
        note = "Compilation failed. Check the program and try again."
        return Decimal("0"), False, attach_verdict_counts(note, outcomes) if protocol == 3 else note
    note = f"Passed {passed}/{count} test cases."
    if protocol == 3:
        note += f" Weight {passed_weight}/{total_weight}."
        labels = [('wrong_output','output mismatch'),('runtime_error','runtime error'),('time_limit','timeout'),('output_limit','output limit')]
        failures = [f'{outcomes.count(key)} {label}' for key,label in labels if key in outcomes]
        if failures: note += ' ' + ', '.join(failures) + '.'
        note = attach_verdict_counts(note, outcomes)
    return awarded, passed_weight == total_weight, note


def run_structured_example(config, language, code, custom_input, *, debug=False):
    """Explicit user input only; never retrieve a saved hidden example."""
    from django.conf import settings
    if debug: raise CodingConfigurationError('Debug replay is not supported for structured assessments.')
    if not getattr(settings,'QUIZ_JUDGE_STRUCTURED_ASSESSMENTS',False):
        raise JudgeUnavailable('Structured assessment mode is not activated.')
    if not isinstance(custom_input,str) or _utf8_size(custom_input)>4096:
        raise CodingConfigurationError('Invalid structured example input.')
    mode=config['assessment_mode']
    probe={**config,'tests':[{'input':custom_input,'expected_output':'null' if mode in ('python_function','ruby_function') else '[]'}]}
    clean=validate_config(probe)
    try: answer=prepare_answer(clean,validate_submission({'language':language,'code':code},clean['languages']))
    except ValueError as exc: raise CodingConfigurationError(str(exc)) from exc
    return run_custom_code(answer['language'],answer['code'],clean['tests'][0]['input'],runtime_profile='standard')


def select_scratch_runtime(language, settings, runtime_profile=None):
    """Resolve only operator-configured images, without running student code.

    None preserves the old quiz/assignment runtime policy. Web Studio passes
    explicit standard/teaching-libraries/data-science profiles only.
    """
    if runtime_profile is not None and (
        type(runtime_profile) is not str or
        runtime_profile not in ('standard', 'data-science', 'teaching-libraries')
    ):
        raise CodingConfigurationError('Unsupported runtime profile.')
    if runtime_profile == 'data-science':
        if language != 'python':
            raise CodingConfigurationError('Data-science runtime is only available for Python.')
        if not getattr(settings, 'QUIZ_JUDGE_DATA_SCIENCE_ENABLED', False):
            raise JudgeUnavailable('Python data-science runtime is disabled by the server administrator.')
        image, ds = getattr(settings, 'QUIZ_JUDGE_DATA_SCIENCE_IMAGE', ''), True
    elif runtime_profile == 'teaching-libraries':
        if not getattr(settings, 'QUIZ_JUDGE_LIBRARIES_ENABLED', False):
            raise JudgeUnavailable('Teaching-libraries runtime is disabled by the server administrator.')
        image, ds = getattr(settings, 'QUIZ_JUDGE_LIBRARIES_IMAGE', ''), False
    elif runtime_profile == 'standard':
        image, ds = getattr(settings, 'QUIZ_JUDGE_IMAGE', ''), False
    else:
        image, ds = _select_judge_image(language, settings)
    if not isinstance(image, str) or not image or image.startswith("-") or any(c.isspace() for c in image):
        raise JudgeUnavailable('Invalid trusted Docker judge image configuration.')
    return image, ds

def run_custom_code(language, code, custom_input, *, debug=False, breakpoints=None, runtime_profile=None):
    """Compile/run a scratch program; never persists answers or exposes hidden tests."""
    if language not in LANGUAGES:
        raise CodingConfigurationError('Unsupported language.')
    if debug and language=='python':
        import re
        if not isinstance(breakpoints,dict) or len(breakpoints)>6:
            raise CodingConfigurationError('Invalid breakpoint map.')
        if any(not isinstance(filename,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,38}\.py',filename)
                or not isinstance(lines,list) or len(lines)>20
                or any(type(line)!=int or not 1<=line<=5000 for line in lines)
                for filename,lines in breakpoints.items()):
            raise CodingConfigurationError('Invalid breakpoint location.')
    try:
        unpack(language, code)
    except ValueError as exc:
        raise CodingConfigurationError(str(exc)) from exc
    if not isinstance(custom_input, str) or _utf8_size(custom_input) > 4096:
        raise CodingConfigurationError('Custom input must be UTF-8 text up to 4096 bytes.')
    from django.conf import settings
    if not getattr(settings, 'QUIZ_JUDGE_ENABLED', False) or not shutil.which('docker'):
        raise JudgeUnavailable('Coding judge is not available.')
    image, ds = select_scratch_runtime(language, settings, runtime_profile)
    payload = {'mode': 'debug' if debug and language == 'python' else 'custom',
               'language': language, 'code': code, 'input': custom_input,
               'breakpoints': (breakpoints or {}) if debug else {}}
    report = _run_sandbox(image, ds, payload, 120 if ds else 90, max_response=1200000)
    try:
        if report.get('status') not in ('success','compile_error','runtime_error','time_limit','output_limit','execution_error'):
            raise ValueError('Unexpected execution status')
        if not isinstance(report.get('stdout'),str) or len(report['stdout'])>32768:
            raise ValueError('Unexpected output')
        graph = report.get('plot_png_b64')
        if graph is not None:
            import base64
            if not ds or language != 'python' or not isinstance(graph,str) or len(graph)>700000:
                raise ValueError('Unexpected graphic response')
            raw = base64.b64decode(graph, validate=True)
            if not (len(raw)<=524288 and raw.startswith(b'\x89PNG\r\n\x1a\n')):
                raise ValueError('Invalid PNG response')
        diagnostics=report.get('stderr','')
        if not isinstance(diagnostics,str) or len(diagnostics)>4096:
            raise ValueError('Unexpected diagnostics')
        if debug and language!='python' and report.get('trace') not in (None, []):
            raise ValueError('Unexpected diagnostic trace')
        if debug and language=='python':
            if report.get('debug_mode')!='python_trace_replay' or not isinstance(report.get('trace'),list) or len(report['trace'])>120:
                raise ValueError('Invalid trace response')
            for event in report['trace']:
                if (not isinstance(event,dict) or
                    set(event)!={'file','line','breakpoint','locals'} or
                    not isinstance(event['file'],str) or len(event['file'])>48 or
                    type(event['line']) is not int or not 1<=event['line']<=5000 or
                    type(event['breakpoint'])!=bool or not isinstance(event['locals'],dict)):
                    raise ValueError('Invalid trace event')
        return {'status':report['status'],'stdout':report['stdout'],
                'stderr':diagnostics, 'exit_code':report.get('exit_code'),
                **({'plot_png_b64':graph} if graph else {}),
                **({'trace':report['trace'],'trace_truncated':bool(report.get('trace_truncated')),
                    'debug_mode':'python_trace_replay'} if debug and language=='python' else
                   {'trace':[],'trace_truncated':False,'debug_mode':'diagnostic_run'} if debug else {})}
    except (ValueError,TypeError,KeyError) as exc:
        raise JudgeUnavailable('Invalid judge response.') from exc
