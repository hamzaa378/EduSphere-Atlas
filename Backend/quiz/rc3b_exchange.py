"""Bounded author-only question exchange using existing question representations."""
from decimal import Decimal, InvalidOperation, localcontext
from core.exceptions import ValidationError, BusinessRuleError

EXTRA_TYPES=('NUMERICAL','SHORT_TEXT','FILL_BLANK','LONG_TEXT','ORDERING','MATCHING')
TYPES=('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE','CODING')+EXTRA_TYPES


def bounded_text(value, size):
    if not isinstance(value,str) or not value.strip() or len(value.strip().encode('utf-8'))>size or '\x00' in value:
        raise ValidationError(f'Expected nonempty text of at most {size} UTF-8 bytes.')
    return value.strip()


def numeric(value, *, tolerance=False):
    if isinstance(value,bool) or not isinstance(value,(int,float,str,Decimal)) or len(str(value))>80:
        raise ValidationError('Invalid numerical rule.')
    try:
        d=Decimal(str(value))
        with localcontext() as ctx:
            ctx.prec=40
            exact=d.is_finite() and abs(d)<Decimal('1e20') and d==d.quantize(Decimal('0.0000000001'))
        if not exact or (tolerance and d<0):
            raise ValueError()
        with localcontext() as ctx:
            ctx.prec=40
            return format(d.quantize(Decimal('0.0000000001')),'f')
    except (InvalidOperation, ValueError, OverflowError):
        raise ValidationError('Numerical rules must fit NUMBER(30,10); tolerance cannot be negative.') from None


def text_list(value, low, high, size):
    if not isinstance(value,list) or not low<=len(value)<=high:raise ValidationError(f'Provide {low}–{high} entries.')
    result=[bounded_text(x,size) for x in value]
    if len({x.casefold() for x in result})!=len(result):raise ValidationError('Entries must be distinct.')
    return result


def extra_config(kind,item):
    if kind=='NUMERICAL':
        rule=item.get('numeric_rule')
        if not isinstance(rule,dict) or set(rule)!={'expected_value','tolerance'}:raise ValidationError('Provide expected_value and tolerance.')
        return {'numeric_rule':{'expected_value':numeric(rule['expected_value']),'tolerance':numeric(rule['tolerance'],tolerance=True)}}
    if kind in ('SHORT_TEXT','FILL_BLANK'):
        # Keywords retain existing grading semantics. Ordered blanks can repeat.
        values=item.get('keywords')
        if not isinstance(values,list) or not 1<=len(values)<=20:raise ValidationError('Provide 1–20 keywords/blank answers.')
        values=[bounded_text(x,200) for x in values]
        if kind=='SHORT_TEXT' and len({x.casefold() for x in values})!=len(values):raise ValidationError('Duplicate keywords.')
        return {'keywords':values}
    if kind=='ORDERING':return {'ordered_items':text_list(item.get('ordered_items'),2,12,1000)}
    if kind=='MATCHING':
        pairs=item.get('pairs')
        if not isinstance(pairs,list) or not 2<=len(pairs)<=12 or any(not isinstance(p,dict) or set(p)!={'left','right'} for p in pairs):raise ValidationError('Provide 2–12 left/right pairs.')
        left=text_list([p['left'] for p in pairs],2,12,1000);right=text_list([p['right'] for p in pairs],2,12,1000)
        return {'pairs':[{'left':l,'right':r} for l,r in zip(left,right)]}
    if kind=='LONG_TEXT':return {}
    raise ValidationError('Unsupported question type.')


def persist_extra(service,user,qid,q):
    role,user_id,instructor_id=user.role,user.user_id,user.instructor_id
    kind=q['question_type']
    if kind=='NUMERICAL':
        rule=q['numeric_rule'];service.configure_numeric_rule(role,qid,rule['expected_value'],rule['tolerance'],instructor_id,user_id)
    elif kind in ('SHORT_TEXT','FILL_BLANK'):
        for i,word in enumerate(q['keywords'],1):service.add_question_keyword(role,qid,i,word,instructor_id,user_id)
    elif kind=='ORDERING':
        for i,item in enumerate(q['ordered_items'],1):service.add_option(user_id,qid,item,'Y',i,user_role=role,instructor_id=instructor_id)
    elif kind=='MATCHING':
        for i,pair in enumerate(q['pairs'],1):
            for side,key,order in [('L','left',i),('R','right',len(q['pairs'])+i)]:
                service.add_option(user_id,qid,pair[key],'Y',order,match_side=side,match_key=f'p{i}',user_role=role,instructor_id=instructor_id)


def export_row(detail):
    """Refuse variant configurations rather than silently lose their behavior."""
    q=detail['question'];kind=q['question_type'];opts=detail['options']
    if detail.get('variant_config'):raise BusinessRuleError('Generated variants must be exported separately; static exchange would lose their behavior.')
    row={'question_type':kind,'question_text':q['question_text'],'topic':q.get('topic_tag') or ''}
    if kind in ('MCQ_SINGLE','MCQ_MULTI'):
        row['options']=[{'text':o['option_text'],'correct':o['is_correct']=='Y'} for o in opts]
    elif kind=='TRUE_FALSE':
        correct=[o['option_text'].strip().upper() for o in opts if o['is_correct']=='Y']
        if len(correct)!=1 or correct[0] not in ('TRUE','FALSE','YES','NO'):raise BusinessRuleError('Unsupported true/false answer representation.')
        row['true_false_correct']='YES' if correct[0] in ('TRUE','YES') else 'NO'
    elif kind=='CODING':row['coding_config']=detail['coding_config']
    elif kind=='NUMERICAL':
        rule=detail['numeric_rule']
        if not rule:raise BusinessRuleError('Numerical rule is missing.')
        row['numeric_rule']={'expected_value':numeric(rule['expected_value']),'tolerance':numeric(rule['tolerance'],tolerance=True)}
    elif kind in ('SHORT_TEXT','FILL_BLANK'):row['keywords']=[k['keyword_text'] for k in detail['keywords']]
    elif kind=='ORDERING':
        orders=[int(o['option_order']) for o in opts]
        if len(set(orders))!=len(orders):raise BusinessRuleError('Ambiguous ordering key.')
        row['ordered_items']=[o['option_text'] for o in sorted(opts,key=lambda o:int(o['option_order']))]
    elif kind=='MATCHING':
        groups={}
        for o in opts:
            key=o.get('match_key');side=o.get('match_side')
            if not key or side not in ('L','R') or side in groups.setdefault(key,{}):raise BusinessRuleError('Ambiguous matching key.')
            groups[key][side]=o['option_text']
        if any(set(g)!={'L','R'} for g in groups.values()):raise BusinessRuleError('Unpaired matching key.')
        row['pairs']=[{'left':g['L'],'right':g['R']} for g in groups.values()]
    elif kind!='LONG_TEXT':raise BusinessRuleError('Unsupported question type.')
    return row
