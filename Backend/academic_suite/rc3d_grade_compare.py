"""Private gradebook import comparison. No write or grading capability."""
import csv,io,re
from academics.registration_eligibility import ident,decimal_value
from core.exceptions import ValidationError,BusinessRuleError
from .phase43_policy import staff
from .reconciliation import collect, classify, ADVISORY, number


def parse_csv(payload):
    if not isinstance(payload,dict) or set(payload)!={'csv'} or not isinstance(payload['csv'],str):raise ValidationError('Provide CSV text only.')
    raw=payload['csv']
    try:
        if len(raw.encode('utf8'))>32768 or '\x00' in raw:raise ValueError()
        reader=csv.reader(io.StringIO(raw,newline=''),strict=True)
        if next(reader,None)!=['enrollment_id','component_id','marks_obtained']:raise ValueError()
        result={}
        for fields in reader:
            if len(result)>=200 or len(fields)!=3:raise ValueError()
            eid,cid,mark=fields
            if not all(re.fullmatch('[1-9][0-9]{0,9}',v) for v in (eid,cid)) or not re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,2})?',mark):raise ValueError()
            key=(ident(int(eid)),ident(int(cid)))
            if key in result:raise ValueError()
            result[key]=decimal_value(mark,999999.99)
        if not result:raise ValueError()
        return result
    except (ValueError,UnicodeError,csv.Error,ValidationError):raise ValidationError('Invalid grade comparison CSV: exact header, 1–200 unique rows, positive IDs and nonnegative marks to two decimal places required.') from None


def compare(user,oid,payload,owns,collector=collect):
    oid=ident(oid);staff(user,oid,owns);requested=parse_csv(payload)
    summary,rows=collector(user,oid,whole=True)
    index={(int(r['enrollment_id']),int(r['component_id'])):r for r in rows}
    if len(index)!=len(rows) or not set(requested)<=set(index):raise ValidationError('One or more rows are outside the selected course inventory. No comparison returned.')
    report=[]
    for key,proposed in requested.items():
        row=index[key];flags,score,_weight=classify(row)
        try:maximum=number(row['max_marks']);valid_max=maximum>0
        except ValueError:maximum=None;valid_max=False
        status='INVALID_COMPONENT' if not valid_max else 'OVER_MAXIMUM' if proposed>maximum else 'REVIEW_REQUIRED' if set(flags)-ADVISORY-{'MISSING_MARK'} else 'MISSING_OFFICIAL_MARK' if score is None else 'MATCH' if score==proposed else 'DIFFERENT'
        report.append({'enrollment_id':key[0],'component_id':key[1],'official_mark':str(score) if score is not None else None,'compared_mark':str(proposed),'maximum':str(maximum) if maximum is not None else None,'status':status,'flags':flags})
    staff(user,oid,owns)
    return {'offering_id':oid,'rows':report,'read_only':True,'note':'Private reconciliation preview only. No changes made. Missing is not zero. Official grading and amendment workflows remain authoritative.'}
