"""Python bounded line-trace replay. Runs only in the disposable judge container.

This is a recorded trace, NOT a live interactive debugger. No host files,
network, grader keys, or other students' data are available to this process.
"""
import json
import os
import runpy
import sys
from pathlib import Path

MAX_EVENTS=80
MAX_LOCALS=4
MAX_BREAKPOINTS=20


def trace_program(workspace, source, breakpoints, trace_path):
    workspace=Path(workspace).resolve()
    source=Path(source).resolve()
    if not source.is_relative_to(workspace):
        raise ValueError('Source outside workspace')
    if not isinstance(breakpoints,dict) or len(breakpoints)>6:
        raise ValueError('Invalid breakpoints')
    safe_breakpoints={}
    for name, lines in breakpoints.items():
        if not isinstance(name,str) or '/' in name or '\\' in name or len(name)>48:
            raise ValueError('Invalid breakpoint filename')
        if not isinstance(lines,list) or len(lines)>MAX_BREAKPOINTS or any(type(n)!=int or not 1<=n<=5000 for n in lines):
            raise ValueError('Invalid breakpoint lines')
        safe_breakpoints[name]=set(lines)
    events=[]
    def on_line(frame,event,arg):
        if event!='line' or len(events)>=MAX_EVENTS:
            return on_line if len(events)<MAX_EVENTS else None
        raw_filename=str(frame.f_code.co_filename)
        if raw_filename.startswith('<'):
            return on_line
        filename=Path(raw_filename).resolve()
        if not filename.is_file() or (filename!=source and not filename.is_relative_to(workspace)):
            return on_line
        name=filename.name
        values={}
        for key,value in frame.f_locals.items():
            if len(values)>=MAX_LOCALS: break
            if not isinstance(key,str) or key.startswith('__'): continue
            # Snapshot only primitive values, never call arbitrary __repr__.
            if type(value) in (int,float,bool,str,type(None)):
                values[key]=str(value)[:48]
        events.append({'file':name,'line':frame.f_lineno,
                       'breakpoint':frame.f_lineno in safe_breakpoints.get(name,set()),
                       'locals':values})
        return on_line
    path=Path(trace_path)
    try:
        sys.path.insert(0,str(workspace))
        sys.settrace(on_line)
        runpy.run_path(str(source),run_name='__main__')
    finally:
        sys.settrace(None)
        path.write_text(json.dumps(events,ensure_ascii=False,separators=(',',':')),encoding='utf-8')


if __name__=='__main__':
    if len(sys.argv)!=5: raise SystemExit(2)
    trace_program(sys.argv[1],sys.argv[2],json.loads(sys.argv[3]),sys.argv[4])
