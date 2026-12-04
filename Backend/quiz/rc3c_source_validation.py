"""Host admission checks before the shared, image-pinned project validator.
Keep the shared host/worker bundle schema identical until a Docker rebuild is
explicitly accepted. Reject ambiguous JSON at all host judge entry points.
"""
import json
from quiz.project_bundle import MARKER, MAX_TOTAL_BYTES, unpack


def strict_unpack(language, code):
    if not isinstance(code,str) or len(code.encode('utf-8'))>MAX_TOTAL_BYTES:
        raise ValueError('Code must be UTF-8 text up to 40 KB.')
    if code.startswith(MARKER):
        def unique_pairs(items):
            result={}
            for key,value in items:
                if key in result:raise ValueError('Duplicate project manifest key.')
                result[key]=value
            return result
        try:json.loads(code[len(MARKER):],object_pairs_hook=unique_pairs)
        except (ValueError,TypeError,RecursionError) as exc:
            raise ValueError('Invalid project file manifest.') from exc
    return unpack(language,code)
