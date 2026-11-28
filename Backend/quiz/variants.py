"""Phase 8: immutable per-attempt numerical and arithmetic MCQ variants.

No student-facing API may return expected values, configuration, or snapshot JSON.
Only integer arithmetic is supported; we never evaluate teacher-supplied code.
"""
import json
import re
import secrets
from decimal import Decimal, InvalidOperation
from core.exceptions import ValidationError, BusinessRuleError

TOKEN = re.compile(r'\{\{\s*(a|b|op)\s*\}\}')
OPERATIONS = {
    'ADD': lambda a,b:a+b,
    'SUBTRACT': lambda a,b:a-b,
    'MULTIPLY': lambda a,b:a*b,
}


def validate_variant_config(raw, question_text):
    if not isinstance(raw, dict):
        raise ValidationError('Variant configuration must be an object.')
    if set(raw) != {'a_min','a_max','b_min','b_max','operation','tolerance'}:
        raise ValidationError('Variant config requires a/b integer ranges, operation and tolerance only.')
    config = {}
    for key in ('a_min','a_max','b_min','b_max'):
        value = raw[key]
        if isinstance(value, bool) or not isinstance(value, int) or abs(value)>10000:
            raise ValidationError(f'{key} must be an integer between -10000 and 10000.')
        config[key] = value
    if config['a_min']>config['a_max'] or config['b_min']>config['b_max']:
        raise ValidationError('Variant minimum must not exceed maximum.')
    if (config['a_max']-config['a_min']+1)*(config['b_max']-config['b_min']+1)<2:
        raise ValidationError('Provide at least two possible variants.')
    operation = str(raw['operation']).upper()
    if operation not in OPERATIONS:
        raise ValidationError('Operation must be ADD, SUBTRACT or MULTIPLY.')
    config['operation'] = operation
    try:
        tolerance = Decimal(str(raw['tolerance']))
    except Exception as exc:
        raise ValidationError('Invalid numerical tolerance.') from exc
    if not tolerance.is_finite() or not Decimal('0')<=tolerance<=Decimal('1000'):
        raise ValidationError('Tolerance must be between 0 and 1000.')
    config['tolerance'] = str(tolerance)
    text = str(question_text or '')
    tokens = set(TOKEN.findall(text))
    if not {'a','b','op'}.issubset(tokens):
        raise ValidationError('Question text must contain {{a}}, {{op}}, and {{b}} placeholders.')
    if len(text)>4000:
        raise ValidationError('Variant question text is too long.')
    return config


def build_variant(config, question_text, *, chooser=None):
    normalized=validate_variant_config(config, question_text)
    chooser = chooser or secrets.randbelow
    a=normalized['a_min']+chooser(normalized['a_max']-normalized['a_min']+1)
    b=normalized['b_min']+chooser(normalized['b_max']-normalized['b_min']+1)
    expected=OPERATIONS[normalized['operation']](a,b)
    text=TOKEN.sub(lambda match: str({'a':a,'b':b,'op':{'ADD':'+','SUBTRACT':'−','MULTIPLY':'×'}[normalized['operation']]}[match.group(1)]),str(question_text))
    return {'question_text':text, 'expected_value':str(expected), 'tolerance':normalized['tolerance']}


def validate_choice_variant_config(raw, question_text, option_ids, question_type='MCQ_SINGLE'):
    """Validate a four-choice arithmetic generator without evaluating user code.

    The question text must contain {{a}}, {{op}}, {{b}}. The answer changes
    between attempts, and each attempt can have a different correct option ID.
    """
    if not isinstance(raw, dict):
        raise ValidationError('Arithmetic choice settings must be an object.')
    qtype = str(question_type).upper()
    kinds = {'MCQ_SINGLE': 'ARITHMETIC_MCQ',
             'MCQ_MULTI': 'ARITHMETIC_MULTI',
             'TRUE_FALSE': 'ARITHMETIC_TRUE_FALSE'}
    if qtype not in kinds or raw.get('kind') != kinds[qtype]:
        raise ValidationError('Variant kind does not match the question type.')
    key = 'false_offset' if qtype == 'TRUE_FALSE' else 'distractor_deltas'
    if set(raw) != {'kind','a_min','a_max','b_min','b_max','operation',key}:
        raise ValidationError('Invalid choice-generator settings.')
    option_rows = list(option_ids)
    ids = [o.get('option_id') if isinstance(o, dict) else o for o in option_rows]
    required = 2 if qtype == 'TRUE_FALSE' else 4
    if (len(ids) != required or any(type(i) is not int or i <= 0 for i in ids)
            or len(set(ids)) != required):
        raise ValidationError(f'Exactly {required} distinct saved choices are required.')
    normalized = validate_variant_config({
        **{k: raw[k] for k in ('a_min','a_max','b_min','b_max','operation')},
        'tolerance': '0',
    }, question_text)
    if qtype == 'TRUE_FALSE':
        offset = raw['false_offset']
        if type(offset) is not int or offset == 0 or abs(offset) > 1000:
            raise ValidationError('False-result offset must be a nonzero integer within ±1000.')
        if not re.search(r'\{\{\s*c\s*\}\}', str(question_text)):
            raise ValidationError('True/False template requires a {{c}} comparison-value placeholder.')
        labels = [str(o.get('option_text', '')).strip().casefold() if isinstance(o,dict) else ''
                  for o in option_rows]
        if set(labels) != {'true','false'}:
            raise ValidationError('True/False options must be labeled True and False.')
        return {'kind': kinds[qtype], **{k: normalized[k] for k in ('a_min','a_max','b_min','b_max','operation')},
                'false_offset': offset}
    deltas = raw[key]
    n_deltas = 3 if qtype == 'MCQ_SINGLE' else 2
    if (not isinstance(deltas,list) or len(deltas) != n_deltas or
            any(type(x) is not int or x == 0 or abs(x)>1000 for x in deltas)
            or len(set(deltas)) != n_deltas):
        raise ValidationError(f'Provide {n_deltas} distinct nonzero integer distractor offsets.')
    return {'kind':kinds[qtype], **{k:normalized[k] for k in ('a_min','a_max','b_min','b_max','operation')},
            'distractor_deltas':list(deltas)}


def build_choice_variant(config, question_text, option_ids, *, chooser=None, question_type='MCQ_SINGLE'):
    qtype = str(question_type).upper()
    norm = validate_choice_variant_config(config, question_text, option_ids, qtype)
    chooser = chooser or secrets.randbelow
    plain = build_variant({k: norm[k] for k in ('a_min','a_max','b_min','b_max','operation')}
                          | {'tolerance':'0'},question_text,chooser=chooser)
    correct = int(plain['expected_value'])
    rows = list(option_ids)
    ids = [int(o['option_id']) if isinstance(o,dict) else int(o) for o in rows]
    if qtype == 'TRUE_FALSE':
        truth = chooser(2)
        if type(truth) is not int or truth not in (0,1):
            raise ValidationError('Invalid truth generator result.')
        displayed = correct if truth else correct + norm['false_offset']
        rendered = re.sub(r'\{\{\s*c\s*\}\}',str(displayed),plain['question_text'])
        labels = [str(o['option_text']).strip().casefold() for o in rows]
        answer_id = ids[labels.index('true' if truth else 'false')]
        return {'kind':'TRUE_FALSE','question_text':rendered,
                'option_texts':{str(i):str(o['option_text']) for i,o in zip(ids,rows)},
                'correct_option_id':answer_id}
    if qtype == 'MCQ_MULTI':
        # Two equivalent expressions with matching visual patterns among
        # decoys: one plain number and one '+ 0' expression in each set.
        # Other two options are nonzero-offset decoys. The fixed option IDs
        # preserve all existing response foreign keys.
        vals = [str(correct), f'({correct}) + 0',
                str(correct + norm['distractor_deltas'][0]),
                f'({correct + norm["distractor_deltas"][1]}) + 0']
        flags = [True,True,False,False]
        for i in range(3,0,-1):
            j=chooser(i+1)
            if type(j) is not int or not 0 <= j <= i:
                raise ValidationError('Invalid shuffle generator result.')
            vals[i],vals[j]=vals[j],vals[i]
            flags[i],flags[j]=flags[j],flags[i]
        return {'kind':'MCQ_MULTI','question_text':plain['question_text'],
                'option_texts':{str(i):t for i,t in zip(ids,vals)},
                'correct_option_ids':[int(i) for i,ok in zip(ids,flags) if ok]}
    vals=[str(correct)]+[str(correct+d) for d in norm['distractor_deltas']]
    pos=chooser(4)
    if type(pos) is not int or not 0<=pos<4:
        raise ValidationError('Invalid choice generator result.')
    options=vals[1:]
    options.insert(pos,vals[0])
    return {'kind':'MCQ_SINGLE','question_text':plain['question_text'],
            'option_texts':{str(i):t for i,t in zip(ids,options)},
            'correct_option_id':ids[pos]}


def parse_snapshot(raw):
    if raw is None or raw == '':
        return None
    try:
        if not isinstance(raw,str) or len(raw)>1_000_000:
            raise ValueError('Invalid snapshot size')
        snapshot = json.loads(raw)
        if (not isinstance(snapshot, dict) or snapshot.get('version')!=1
                or set(snapshot) not in ({'version','questions'},{'version','questions','selected_question_ids'})
                or not isinstance(snapshot.get('questions'),dict)
                or len(snapshot['questions'])>500):
            raise ValueError('Invalid snapshot')
        for key, value in snapshot['questions'].items():
            if not str(key).isdigit() or not isinstance(value,dict):
                raise ValueError('Invalid question snapshot')
            if not isinstance(value.get('question_text'),str) or len(value['question_text'])>4000:
                raise ValueError('Invalid text')
            if value.get('kind') in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE'):
                if set(value) != ({'kind','question_text','option_texts','correct_option_ids'} if value['kind']=='MCQ_MULTI' else {'kind','question_text','option_texts','correct_option_id'}):
                    raise ValueError('Invalid choice snapshot fields')
                options=value['option_texts']
                if (not isinstance(options,dict) or len(options)!=(2 if value['kind']=='TRUE_FALSE' else 4) or
                        any(not isinstance(i,str) or not i.isdigit() or int(i)<=0 or
                            not isinstance(label,str) or len(label)>200 for i,label in options.items())):
                    raise ValueError('Invalid option snapshot')
                if value['kind']=='MCQ_MULTI':
                    keys=value['correct_option_ids']
                    if (not isinstance(keys,list) or len(keys)!=2 or
                            any(type(i) is not int or str(i) not in options for i in keys) or
                            len(set(keys))!=2):
                        raise ValueError('Invalid multi-select answer keys')
                elif (type(value['correct_option_id']) is not int or
                      str(value['correct_option_id']) not in options):
                    raise ValueError('Invalid correct option')
            else:
                if set(value) != {'question_text','expected_value','tolerance'}:
                    raise ValueError('Invalid numerical snapshot fields')
                for field in ('expected_value','tolerance'):
                    if not Decimal(str(value[field])).is_finite():
                        raise ValueError('Invalid numerical answer')
                if Decimal(str(value['tolerance']))<0:
                    raise ValueError('Negative tolerance')
        return snapshot['questions']
    except (ValueError,TypeError,KeyError,OverflowError,InvalidOperation) as exc:
        raise BusinessRuleError('Stored quiz variant snapshot is invalid; contact the instructor.') from exc


def require_snapshot(configured_ids, snapshot):
    """Fail closed: no original answer can be used if snapshot is absent."""
    missing={str(qid) for qid in configured_ids} - set(snapshot or {})
    if missing:
        raise BusinessRuleError('This quiz attempt is missing its immutable question variants.')


def apply_grading_snapshot(questions, snapshot):
    snapshot=snapshot or {}
    for question in questions:
        qid=str(question['question_id'])
        if question.get('variant_config'):
            require_snapshot([qid],snapshot)
            value=snapshot[qid]
            qtype=str(question['question_type']).upper()
            if qtype=='NUMERICAL' and set(value)=={'question_text','expected_value','tolerance'}:
                question['question_text']=value['question_text']
                question['numeric_rule']={'expected_value':value['expected_value'],'tolerance':value['tolerance']}
            elif qtype in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE') and value.get('kind')==qtype:
                options=question.get('options',[])
                if {str(item['option_id']) for item in options}!=set(value['option_texts']):
                    raise BusinessRuleError('Saved MCQ variant does not match available options.')
                question['question_text']=value['question_text']
                for item in options:
                    item['option_text']=value['option_texts'][str(item['option_id'])]
                    item['is_correct']='Y' if item['option_id'] in (value['correct_option_ids'] if qtype=='MCQ_MULTI' else [value['correct_option_id']]) else 'N'
            else:
                raise BusinessRuleError('Stored variant type does not match the question.')
    return questions
