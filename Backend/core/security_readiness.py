"""Non-secret, administrator-only configuration readiness. No network probes."""
import os
from pathlib import Path
from django.conf import settings


def report():
    from .local_state import configured
    checks=[]
    def add(key,state,note):checks.append({'key':key,'state':state,'note':note})
    for key,setting in [('shared_auth','AUTH_REDIS_URL'),('judge_capacity','QUIZ_JUDGE_REDIS_URL'),('tls','PRODUCTION_TLS_REQUIRED'),('isolated_grading','QUIZ_JUDGE_ISOLATED_CASES'),('structured_grading','QUIZ_JUDGE_STRUCTURED_ASSESSMENTS'),('private_verdicts','QUIZ_JUDGE_PRIVATE_VERDICT_HISTORY')]:
        add(key,'configured' if getattr(settings,setting,False) else 'disabled','Configuration only; native acceptance is separate.')
    required=getattr(settings,'ADMIN_MFA_REQUIRED',False)
    from accounts.shared_security import _secret
    seeds=getattr(settings,'ADMIN_MFA_SECRETS',{})
    valid=bool(seeds) and len(set(seeds.values()))==len(seeds) if isinstance(seeds,dict) and all(isinstance(v,str) for v in seeds.values()) else False
    if valid:
        try:
            for uid in seeds:
                if str(int(uid))!=uid or int(uid)<=0:raise ValueError()
                _secret({'user_id':int(uid)})
        except (ValueError,TypeError,KeyError):valid=False
    add('administrator_mfa','disabled' if not required else 'configured' if valid and getattr(settings,'AUTH_REDIS_URL','') else 'review','Seed format and uniqueness only; active-account coverage and replay store not tested.')
    scanner=getattr(settings,'RC2D_UPLOAD_SCANNER','');scan_required=getattr(settings,'RC2D_UPLOAD_SCAN_REQUIRED',False)
    p=Path(scanner) if scanner else None
    scanner_ok=bool(p and p.is_absolute() and p.is_file() and (os.name!='nt' or p.suffix.lower()=='.exe'))
    add('upload_scanner','configured' if scanner_ok else 'review' if scan_required or scanner else 'disabled','Local executable presence only; no scan performed.')
    add('upload_scan_required','configured' if scan_required else 'disabled','When required, failures must deny uploads.')
    add('operational_state','configured' if configured() else 'disabled','Private single-host state; verify path ACL, backup and restore separately.')
    add('assigned_peer_reviews','configured' if getattr(settings,'RC2E_ASSIGNED_REVIEWS_ENABLED',False) and configured() else 'review' if getattr(settings,'RC2E_ASSIGNED_REVIEWS_ENABLED',False) else 'disabled','Optional private single-host formative review state; no official grades.')
    add('admin_reauthentication','configured' if getattr(settings,'JWT_ADMIN_REAUTH_MINUTES',0)>0 else 'disabled','Initial sign-in freshness, not refresh freshness.')
    add('versioned_course_resources','review' if getattr(settings,'RC3A_RESOURCE_LIBRARY_ENABLED',False) else 'disabled','Candidate schema and native Oracle acceptance required; no database probe performed.')
    queue=getattr(settings,'RC3C_LAB_QUEUE_ENABLED',False)
    add('practice_job_queue','review' if queue else 'disabled','Private single-host practice queue; worker, ACL and native acceptance required.')
    from .rc3g3_infrastructure import redis_configuration
    for label,setting in [('auth_redis_transport','AUTH_REDIS_URL'),('judge_redis_transport','QUIZ_JUDGE_REDIS_URL')]:
        info=redis_configuration(getattr(settings,setting,''))
        add(label,info['state'],'Transport and credential configuration only; verify ACL, persistence, failover and replay safety separately.')
    add('operator_recovery','review','Operator-assisted only; independent identity verification and coordinated MFA recovery required.')
    add('security_review','configured' if configured() else 'disabled','Single-host aggregate review queue; operator refresh required.')
    add('native_acceptance','not_verified','Oracle, Redis, Docker, browser and dependency evidence must be verified separately.')
    return {'checks':checks,'session_days':{'staff_and_student':getattr(settings,'JWT_ABSOLUTE_SESSION_DAYS',30),'administrator':getattr(settings,'JWT_ADMIN_SESSION_DAYS',1)},'note':'Configuration report only. No secrets, paths, URLs or live service probes.'}
