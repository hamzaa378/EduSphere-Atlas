from django.conf import settings
from database.connection import oracle_transaction
from database.query import fetch_one,execute
from database.schema import object_name as t
from core.exceptions import BusinessRuleError,PermissionDeniedError
from academics.registration_eligibility import ident

def enabled():return bool(getattr(settings,'EDU67_PERSISTENCE_ENABLED',False))
def require_enabled():
    if not enabled():raise BusinessRuleError('Resource bookmarks require approved Migration 31 and explicit activation.')
class OracleBookmarks:
    transaction=staticmethod(oracle_transaction)
    def lock_user(self,uid):
        if not fetch_one(f"SELECT USER_ID FROM {t('LMS_USER')} WHERE USER_ID=? AND ACCOUNT_STATUS='ACTIVE' FOR UPDATE",(uid,)):raise PermissionDeniedError('Active account required.')
    def allowed(self,user,mid):
        sql=f'SELECT m.MATERIAL_ID FROM {t("COURSE_MATERIAL")} m WHERE m.MATERIAL_ID=?';params=[mid]
        if user.role=='STUDENT':
            sql+=f" AND EXISTS (SELECT 1 FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=m.OFFERING_ID AND e.STUDENT_ID=? AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED'))";params.append(ident(user.student_id))
        elif user.role=='INSTRUCTOR':
            sql+=f" AND EXISTS (SELECT 1 FROM {t('OFFERING_INSTRUCTOR')} i WHERE i.OFFERING_ID=m.OFFERING_ID AND i.INSTRUCTOR_ID=?)";params.append(ident(user.instructor_id))
        elif user.role!='ADMIN':raise PermissionDeniedError('Academic account required.')
        return bool(fetch_one(sql,tuple(params)))
    def exists(self,uid,mid):return bool(fetch_one(f'SELECT MATERIAL_ID FROM {t("EDU67_BOOKMARK")} WHERE USER_ID=? AND MATERIAL_ID=?',(uid,mid)))
    def count(self,uid):return int(fetch_one(f'SELECT COUNT(*) AS N FROM {t("EDU67_BOOKMARK")} WHERE USER_ID=?',(uid,))['n'])
    def add(self,uid,mid):
        if execute(f'INSERT INTO {t("EDU67_BOOKMARK")} (USER_ID,MATERIAL_ID) VALUES (?,?)',(uid,mid))!=1:raise BusinessRuleError('Bookmark not saved.')
    def remove(self,uid,mid):execute(f'DELETE FROM {t("EDU67_BOOKMARK")} WHERE USER_ID=? AND MATERIAL_ID=?',(uid,mid))
