"""Oracle adapter; dates rendered and compared in UTC using the database clock."""
from database.connection import oracle_transaction
from database.query import fetch_one, execute
from database.schema import object_name as t
from core.audit import log_activity
from core.exceptions import BusinessRuleError


class OracleRegistrationWindow:
    transaction = staticmethod(oracle_transaction)

    def snapshot(self, sid, *, lock):
        return fetch_one(f'''SELECT TO_CHAR(REGISTRATION_OPENS_UTC,'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS OPENS_UTC,
          TO_CHAR(REGISTRATION_CLOSES_UTC,'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS CLOSES_UTC, REGISTRATION_REVISION AS REVISION,
          CASE WHEN REGISTRATION_OPENS_UTC IS NULL THEN 'UNRESTRICTED'
               WHEN SYS_EXTRACT_UTC(SYSTIMESTAMP)<REGISTRATION_OPENS_UTC THEN 'BEFORE_OPEN'
               WHEN SYS_EXTRACT_UTC(SYSTIMESTAMP)>=REGISTRATION_CLOSES_UTC THEN 'CLOSED' ELSE 'OPEN' END AS WINDOW_STATUS
          FROM {t('SEMESTER')} WHERE SEMESTER_ID=?''' + (' FOR UPDATE' if lock else ''), (sid,))

    def update(self, sid, opens, closes, expected):
        if opens is None and closes is None:
            changed = execute(f"UPDATE {t('SEMESTER')} SET REGISTRATION_OPENS_UTC=NULL, REGISTRATION_CLOSES_UTC=NULL, REGISTRATION_REVISION=REGISTRATION_REVISION+1 WHERE SEMESTER_ID=? AND REGISTRATION_REVISION=?", (sid, expected))
        else:
            changed = execute(f'''UPDATE {t('SEMESTER')} SET
          REGISTRATION_OPENS_UTC=TO_TIMESTAMP(?,'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
          REGISTRATION_CLOSES_UTC=TO_TIMESTAMP(?,'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
          REGISTRATION_REVISION=REGISTRATION_REVISION+1 WHERE SEMESTER_ID=? AND REGISTRATION_REVISION=?''',
          (opens, closes, sid, expected))
        if changed != 1:
            raise BusinessRuleError('Registration policy update conflict.')

    def audit(self, actor, sid, old, opens, closes):
        log_activity(actor, 'MASTER_DATA_UPDATED', f"Semester {sid} registration window: {old['opens_utc']} / {old['closes_utc']} -> {opens} / {closes}; revision {old['revision']+1}")
