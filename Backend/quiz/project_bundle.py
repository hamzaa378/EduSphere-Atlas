"""Validated, single-CLOB multi-file source envelope for the isolated judge.

A main source file is always required. Extra flat filenames are strictly restricted:
no directories, absolute paths, symlinks, dotfiles or arbitrary extensions.
No student-controlled command, entrypoint or filesystem path is accepted.
"""
import json
import re

MARKER = 'EDUSPHERE_PROJECT_V1\n'
MAX_TOTAL_BYTES = 40000
MAX_HELPER_BYTES = 12000
MAX_HELPERS = 5
EXTENSIONS = {
    'python': ('.py',), 'javascript': ('.js',), 'typescript': ('.ts',),
    'c': ('.c', '.h'), 'cpp': ('.cpp', '.hpp', '.h'),
    'java': ('.java',), 'go': ('.go',), 'ruby': ('.rb',),
    'php': ('.php',), 'perl': ('.pl', '.pm'),
}
MAIN_FILES = {'python':'main.py','javascript':'main.js','c':'main.c',
              'cpp':'main.cpp','typescript':'main.ts','java':'Main.java','go':'main.go',
              'ruby':'main.rb','php':'main.php','perl':'main.pl'}
PATTERN = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,38}\.[A-Za-z0-9]{1,4}$')


def normalize_project(language, main, files=None):
    if language not in EXTENSIONS or not isinstance(main, str):
        raise ValueError('Invalid project language or main source.')
    if files is None:
        files = {}
    if not isinstance(files, dict) or len(files) > MAX_HELPERS:
        raise ValueError('A project can have at most five helper files.')
    seen = {MAIN_FILES[language].casefold()}
    clean = {}
    for name, text in files.items():
        if (not isinstance(name, str) or not PATTERN.fullmatch(name) or
                not name.endswith(EXTENSIONS[language]) or name.casefold() in seen):
            raise ValueError('Invalid, duplicate, or unsupported helper filename.')
        if not isinstance(text, str) or len(text.encode('utf-8')) > MAX_HELPER_BYTES:
            raise ValueError('Helper file must be UTF-8 source of at most 12 KB.')
        seen.add(name.casefold())
        clean[name] = text
    if len(main.encode('utf-8')) + sum(len(v.encode('utf-8')) for v in clean.values()) > MAX_TOTAL_BYTES:
        raise ValueError('Combined project source exceeds 40 KB.')
    return {'main': main, 'files': dict(sorted(clean.items()))}


def unpack(language, code):
    if not isinstance(code, str) or len(code.encode('utf-8')) > MAX_TOTAL_BYTES:
        raise ValueError('Code must be UTF-8 text up to 40 KB.')
    if not code.startswith(MARKER):
        return normalize_project(language, code)
    try:
        obj = json.loads(code[len(MARKER):])
    except (ValueError, TypeError) as exc:
        raise ValueError('Invalid project file manifest.') from exc
    if not isinstance(obj, dict) or set(obj) != {'main','files'}:
        raise ValueError('Project manifest must contain only main and files.')
    return normalize_project(language, obj['main'], obj['files'])


def pack(language, main, files):
    project = normalize_project(language, main, files)
    if not project['files']:
        return project['main']
    output = MARKER + json.dumps(project, separators=(',', ':'), ensure_ascii=False)
    if len(output.encode('utf-8')) > MAX_TOTAL_BYTES:
        raise ValueError('Stored source exceeds 40 KB with project metadata.')
    return output
