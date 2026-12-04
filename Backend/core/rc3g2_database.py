"""Offline migration, privilege and index contracts. No SQL execution."""
import hashlib
import re
from pathlib import Path
from .rc3g_schema import CANDIDATES, TABLES, SEQUENCES, FLAGS, baseline_tables

IDENT = re.compile(r'[A-Z][A-Z0-9_$#]{0,127}\Z')
GRANT = re.compile(r'^GRANT\s+(.+?)\s+ON\s+(\w+)\s+TO\s+EDUSPHERE_APP\s*;', re.M | re.I | re.S)

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def grant_contract(sql):
    """Parse only the source's explicit direct application grants; fail on unfamiliar syntax."""
    sql=re.sub(r'--[^\n]*','',sql).upper()
    statements=list(GRANT.finditer(sql))
    if len(statements)!=len(re.findall(r'^GRANT\b',sql,re.M)):
        raise ValueError('Unrecognized source grant')
    objects=set(); columns=set()
    for match in statements:
        privileges, name=match.groups()
        column_grant=re.fullmatch(r'(UPDATE|INSERT|REFERENCES)\s*\(([^()]+)\)',privileges.strip())
        if column_grant:
            privilege, names=column_grant.groups()
            for column in names.split(','):
                column=column.strip()
                if not IDENT.fullmatch(column):raise ValueError('Invalid column')
                columns.add((name,column,privilege))
        else:
            for p in privileges.split(','):
                p=p.strip()
                if p not in {'SELECT','INSERT','UPDATE','DELETE','EXECUTE','REFERENCES'}:raise ValueError('Unknown source privilege')
                objects.add((name,p))
    return objects,columns

def source_plan(root):
    root=Path(root); base=root/'Database/install.sql'
    text=base.read_text(encoding='utf-8-sig')
    names=set(re.findall(r'^CREATE TABLE\s+(\w+)\s*\(',text,re.M|re.I))
    if names!=baseline_tables() or len(names)!=76:raise ValueError('Baseline mismatch')
    objects,columns=grant_contract(text); steps=[]; candidate_names=set()
    for c in CANDIDATES:
        path=root/'Database/candidates'/c.script; sql=path.read_text(encoding='utf8')
        tables=set(re.findall(r'^CREATE TABLE\s+(\w+)\s*\(',sql,re.M|re.I))
        sequences=set(re.findall(r'^CREATE SEQUENCE\s+(\w+)',sql,re.M|re.I))
        indexes=set(re.findall(r'^CREATE (?:UNIQUE )?INDEX\s+(\w+)',sql,re.M|re.I))
        created=tables|sequences|indexes
        if tables!=set(c.tables) or sequences!=set(c.sequences) or created&(names|candidate_names) or re.search(r'^\s*(DROP|DELETE|TRUNCATE|ALTER)\b',sql,re.M|re.I):raise ValueError('Candidate mismatch')
        if 'WHENEVER SQLERROR EXIT' not in sql:raise ValueError('Missing fail-fast directive')
        candidate_names.update(created)
        o,k=grant_contract(sql); objects.update(o);columns.update(k)
        steps.append({'file':c.script,'sha256':sha(path),'tables':sorted(tables),'sequences':sorted(sequences),'indexes':sorted(indexes),'expected_table_count_after':76+sum(len(s['tables']) for s in steps)+len(tables)})
    return {'status':'PLAN_ONLY','baseline_sha256':sha(base),'baseline_tables':sorted(names),'candidate_tables':sorted(TABLES),'candidate_objects':sorted(candidate_names),'candidate_flags':sorted(FLAGS),'steps':steps,'combined_object_grants':sorted(objects),'combined_column_grants':sorted(columns),'activation_approved':False,'recovery':'Oracle DDL auto-commits. On partial application stop; restore a verified disposable backup. Never rerun blindly.'}

def grant_drift(expected, actual_objects, actual_columns):
    """Owner dictionary rows include all grantees; unexpected PUBLIC/role grants require review."""
    eo,ec=expected
    ao=set();ac=set();delegable=[];other=[]
    for grantee,name,privilege,grantable in actual_objects:
        if grantee=='EDUSPHERE_APP':ao.add((name,privilege))
        else:other.append(('OBJECT',grantee,name,privilege))
        if grantable=='YES':delegable.append(('OBJECT',grantee,name,privilege))
    for grantee,name,column,privilege,grantable in actual_columns:
        if grantee=='EDUSPHERE_APP':ac.add((name,column,privilege))
        else:other.append(('COLUMN',grantee,name,column,privilege))
        if grantable=='YES':delegable.append(('COLUMN',grantee,name,column,privilege))
    result={'missing_object_grants':sorted(eo-ao),'unexpected_object_grants':sorted(ao-eo),'missing_column_grants':sorted(ec-ac),'unexpected_column_grants':sorted(ac-ec),'delegable_grants':sorted(delegable),'other_grantees_review':sorted(other)}
    result['status']='REVIEW' if any(result.values()) else 'MATCH_SOURCE_DIRECT_GRANTS'
    return result

def fk_index_coverage(fks,indexes):
    """Rows: (table, FK name, ordered columns); (table,index,columns,status,visibility,type,partitioned).
    Only simple visible valid nonpartitioned normal indexes count as verified candidates.
    """
    report=[]
    for table,name,cols in sorted(fks):
        matches=sorted(i for t,i,ic,s,v,k,p in indexes if t==table and s=='VALID' and v=='VISIBLE' and k=='NORMAL' and p=='NO' and len(ic)>=len(cols) and set(ic[:len(cols)])==set(cols))
        report.append({'table':table,'constraint':name,'columns':list(cols),'covering_indexes':matches,'status':'COVERED' if matches else 'REVIEW_INDEX'})
    return report

def compare_counts(before,after):
    """Compare externally captured owner table counts, never approve activation."""
    expected=baseline_tables()
    for counts,keys in ((before,expected),(after,expected|TABLES)):
        if set(counts)!=keys or any(type(v) is not int or v<0 for v in counts.values()):raise ValueError('Invalid exact count inventory')
    changed=sorted(k for k in expected if before[k]!=after[k]);nonempty=sorted(k for k in TABLES if after[k])
    return {'status':'REVIEW' if changed or nonempty else 'MATCH_COUNTS_ONLY','changed_baseline_tables':changed,'nonempty_candidate_tables':nonempty,'activation_approved':False}
