"""JavaScript function adapter rehearsal only; not registered in official grading.
The wrapper and student source run in the same sandbox process. Export and arity
checks are a functional contract, not a tamper-proof grading boundary.
"""
import json
from quiz.structured_assessment import canonical, identifier, strict_json
from quiz.project_bundle import pack

RUNNER = r'''"use strict";
const fs = require("fs");
const parse = JSON.parse.bind(JSON);
const stringify = JSON.stringify.bind(JSON);
const args = parse(fs.readFileSync(0,"utf8"));
const out = process.stdout.write.bind(process.stdout);
const own = Object.prototype.hasOwnProperty;
const student = require("./student_solution.js");
if (!student || !own.call(student, NAME) || typeof student[NAME] !== "function" || student[NAME].length !== ARITY) throw Error("Required export or arity mismatch");
const value = student[NAME](...args);
function checked(v, depth=0) {
 if (depth>12) throw Error("Return depth");
 if (v===null || typeof v==="boolean" || typeof v==="string") return v;
 if (typeof v==="number" && Number.isFinite(v) && Math.abs(v)<=Number.MAX_SAFE_INTEGER) return v;
 if (Array.isArray(v) && v.length<=256 && Object.keys(v).length===v.length) return v.map(x=>checked(x,depth+1));
 if (v && typeof v==="object" && (Object.getPrototypeOf(v)===Object.prototype || Object.getPrototypeOf(v)===null)) {
  const keys=Object.keys(v);if(keys.length>64)throw Error("Too many keys");
  const clean=Object.create(null);for(const k of keys.sort())clean[k]=checked(v[k],depth+1);return clean;
 }
 throw Error("Unsupported return value");
}
const rendered=stringify(checked(value));
if(Buffer.byteLength(rendered,"utf8")>8192)throw Error("Return size");
out(rendered+"\n");
'''


def prepare(name, parameters, source, input_json):
    if (not identifier(name) or name in ('__proto__','constructor','prototype') or not isinstance(parameters,list)
            or len(parameters)>8 or any(not identifier(p) for p in parameters) or len(set(parameters))!=len(parameters)):
        raise ValueError('Invalid function export or parameter metadata.')
    if not isinstance(source,str) or not source.strip() or len(source.encode('utf-8'))>12000:
        raise ValueError('Invalid JavaScript function source.')
    if not isinstance(input_json,str) or len(input_json.encode('utf-8'))>4096:
        raise ValueError('Invalid argument input.')
    try:
        args=strict_json(input_json)
        if not isinstance(args,list) or len(args)!=len(parameters):raise ValueError('Argument count mismatch.')
        stdin=canonical(args)
        if len(stdin.encode('utf-8'))>4096:raise ValueError('Canonical arguments exceed limit.')
    except (TypeError,ValueError,RecursionError,UnicodeError) as exc:
        raise ValueError('Invalid function arguments.') from exc
    main='const NAME = '+json.dumps(name)+';\nconst ARITY = '+str(len(parameters))+';\n'+RUNNER
    return {'language':'javascript','code':pack('javascript',main,{'student_solution.js':source}),'input':stdin}


def parse_result(report):
    if not isinstance(report,dict) or report.get('status')!='success' or type(report.get('exit_code')) is not int or report.get('exit_code')!=0:
        raise ValueError('Function rehearsal did not complete successfully.')
    text=report.get('stdout')
    if not isinstance(text,str) or len(text.encode('utf-8'))>8193:
        raise ValueError('Invalid or oversized function output.')
    try:
        result=canonical(strict_json(text))
        if len(result.encode('utf-8'))>8192:raise ValueError('Canonical output exceeds limit.')
        return result
    except (ValueError,TypeError,RecursionError,UnicodeError) as exc:
        raise ValueError('Function returned invalid JSON.') from exc
