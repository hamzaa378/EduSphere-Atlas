"""Bounded, manually-graded HTML/CSS/browser JavaScript assignment project envelope."""
import json
from core.exceptions import ValidationError

MARKER='EDUSPHERE_WEB_PROJECT_V1\n'
LIMIT=40_000

def parse_web_project(raw):
    if not isinstance(raw,str) or not raw.startswith(MARKER):
        raise ValidationError('Web assignments require an HTML/CSS/JavaScript project.')
    if len(raw.encode('utf-8'))>LIMIT:
        raise ValidationError('Web project exceeds 40 KB total.')
    try:
        obj=json.loads(raw[len(MARKER):])
    except (TypeError,ValueError) as exc:
        raise ValidationError('Web project JSON is invalid.') from exc
    if not isinstance(obj,dict) or set(obj)!={'html','css','js'}:
        raise ValidationError('Web project must contain exactly html, css and js source.')
    if any(not isinstance(obj[k],str) or len(obj[k])>40000 for k in obj):
        raise ValidationError('Web project source must be text.')
    if not obj['html'].strip():
        raise ValidationError('HTML source is required.')
    return obj
