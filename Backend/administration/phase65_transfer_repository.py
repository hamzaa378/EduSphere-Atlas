from django.conf import settings
from academics.registration_extension_repository import OracleRegistrationExtension
from academics.repository import drop_enrollment
from database.query import fetch_one
from database.schema import object_name as t

class OracleSectionTransfer(OracleRegistrationExtension):
    def write_enabled(self):
        return bool(getattr(settings,'EDU65_TRANSFER_WRITES_ENABLED',False) and getattr(settings,'EDU41_REGISTRATION_ENABLED',False) and getattr(settings,'EDU47_HOLDS_ENABLED',False))
    def early_unused(self,sid,source,term):
        row=fetch_one(f'''SELECT CASE WHEN s.SEMESTER_START_DATE>TRUNC(SYSDATE)
          AND NOT EXISTS (SELECT 1 FROM {t('CLASS_SESSION')} WHERE OFFERING_ID=?)
          AND NOT EXISTS (SELECT 1 FROM {t('GRADING_SCHEME')} WHERE OFFERING_ID=?)
          AND NOT EXISTS (SELECT 1 FROM {t('EDU18_MODULE')} WHERE OFFERING_ID=?)
          THEN 1 ELSE 0 END AS ELIGIBLE
          FROM {t('SEMESTER')} s WHERE s.SEMESTER_ID=?''',(source,source,source,term))
        return bool(row and row['eligible']==1)
    def drop(self,sid,oid):return drop_enrollment(sid,oid)
