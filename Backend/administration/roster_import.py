"""Strict CSV to existing authenticated, signed enrollment batch contract."""
import csv
import io
import re
from .bulk_enrollment import MAX_STUDENTS, process
from academics.registration_eligibility import require_role, ident
from core.exceptions import ValidationError


def parse_roster(text):
    if not isinstance(text,str) or not 1<=len(text)<=8192:raise ValidationError('Roster CSV must be 1 to 8192 characters.')
    try:
        reader=csv.reader(io.StringIO(text.removeprefix('\ufeff'),newline=''),strict=True)
        if next(reader,None)!=['student_id']:raise ValidationError('CSV header must be student_id.')
        ids=[]
        for row in reader:
            if len(row)!=1 or not re.fullmatch(r'[1-9][0-9]{0,9}',row[0]):raise ValidationError('Each CSV row must contain one positive student_id.')
            ids.append(ident(int(row[0])))
            if len(ids)>MAX_STUDENTS:raise ValidationError('Maximum 50 students per batch.')
        if not ids or len(ids)!=len(set(ids)):raise ValidationError('CSV must contain unique student identifiers.')
        return sorted(ids)
    except csv.Error:raise ValidationError('Malformed roster CSV.') from None


def roster(user,payload,repo,secret,*,commit=False,now=None):
    require_role(user,'ADMIN')
    expected={'offering_id','csv'}|({'confirm','preview_token'} if commit else set())
    if not isinstance(payload,dict) or set(payload)!=expected:raise ValidationError('Invalid roster request fields.')
    converted={k:v for k,v in payload.items() if k!='csv'}
    converted['student_ids']=parse_roster(payload['csv'])
    return process(user,converted,repo,secret,commit=commit,now=now)
