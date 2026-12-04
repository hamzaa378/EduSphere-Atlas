"""Migration 35 candidate contract: pure inventory checks, no DDL or DML."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Candidate:
    script: str
    tables: tuple
    sequences: tuple
    flags: tuple

CANDIDATES=(
    Candidate('rc3a_resource_library.sql',('RC3A_RESOURCE','RC3A_RESOURCE_VERSION'),('RC3A_RESOURCE_SEQ',),('RC3A_RESOURCE_LIBRARY_ENABLED',)),
    Candidate('rc3b_group_contribution.sql',('RC3B_GROUP_CONTRIBUTION',),(),('RC3B_GROUP_CONTRIBUTIONS_ENABLED',)),
    Candidate('rc3e_practice_review.sql',('RC3E_PRACTICE_REVIEW',),('RC3E_REVIEW_SEQ',),('RC3E_PRACTICE_REVIEW_ENABLED',)),
    Candidate('rc3f_teaching_support.sql',('RC3F_TEACHING_ITEM','RC3F_COURSE_SUPPORT'),(),('RC3F_TEACHING_LIBRARY_ENABLED','RC3F_COURSE_SUPPORT_ENABLED')),
)
TABLES=frozenset(t for c in CANDIDATES for t in c.tables)
SEQUENCES=frozenset(s for c in CANDIDATES for s in c.sequences)
FLAGS=frozenset(f for c in CANDIDATES for f in c.flags)

def inspect_inventory(baseline,visible,flags):
    baseline=set(baseline); visible=set(visible)
    missing=sorted(baseline-visible); extra=sorted(visible-baseline-TABLES)
    installed=visible&TABLES
    active=sorted(f for f in FLAGS if flags.get(f,False))
    state='BASELINE_ONLY' if not installed else 'ALL_CANDIDATE_TABLES_VISIBLE' if installed==TABLES else 'PARTIAL_CANDIDATE_INVENTORY'
    if missing or extra or len(baseline)!=76: state='INVENTORY_MISMATCH'
    return {'state':state,'baseline_count':len(baseline),'visible_count':len(visible),'missing_baseline':missing,'unexpected_tables':extra,'candidate_tables':sorted(installed),'missing_candidate_tables':sorted(TABLES-installed),'active_candidate_flags':active,'safe_baseline':state=='BASELINE_ONLY' and not active,'activation_approved':False,'note':'Visibility only; not migration, grants, constraints or recovery acceptance.'}

def baseline_tables():
    from administration.phase75_schema import BASE,NEW
    return BASE|NEW
