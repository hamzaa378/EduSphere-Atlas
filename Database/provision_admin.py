"""Generate local-only first-admin SQL. No network or database credentials used."""
import base64, getpass, hashlib, secrets, string
from pathlib import Path

def main():
    output = Path(__file__).with_name('admin.generated.sql')
    if output.exists():
        raise SystemExit('Refusing to overwrite existing generated SQL; remove it privately after use.')
    password = getpass.getpass('Password for ATLAS_ADMIN (at least 14 characters): ')
    if len(password) < 14 or password != getpass.getpass('Repeat password: '):
        raise SystemExit('Password too short or mismatch; no file generated.')
    salt = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(22))
    iterations = 1000000
    digest = base64.b64encode(hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt.encode('ascii'),iterations)).decode('ascii')
    encoded = f'pbkdf2_sha256${iterations}${salt}${digest}'
    sql = f"""SET DEFINE OFF
SET SERVEROUTPUT ON
WHENEVER OSERROR EXIT FAILURE ROLLBACK
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
DECLARE n NUMBER; uid NUMBER;
BEGIN
 IF USER <> 'EDUSPHERE_OWNER' OR SYS_CONTEXT('USERENV','CON_NAME') <> 'XEPDB1' THEN
  RAISE_APPLICATION_ERROR(-20990,'Wrong owner or PDB'); END IF;
 SELECT COUNT(*) INTO n FROM USER_TABLES;
 IF n<>76 THEN RAISE_APPLICATION_ERROR(-20993,'Full Atlas schema required'); END IF;
 SELECT COUNT(*) INTO n FROM LMS_USER;
 IF n<>0 THEN RAISE_APPLICATION_ERROR(-20994,'Only for an empty account catalog'); END IF;
 INSERT INTO LMS_USER(Username,Password_Hash,Email,Role,Account_Status)
 VALUES ('ATLAS_ADMIN','{encoded}','atlas.admin@example.invalid','ADMIN','ACTIVE') RETURNING User_ID INTO uid;
 INSERT INTO ADMIN(User_ID,Admin_Name) VALUES (uid,'Atlas Administrator');
END;
/
COMMIT;
PROMPT PASS: FIRST_ADMIN_CREATED
EXIT SUCCESS
"""
    with output.open('x', encoding='ascii') as f: f.write(sql)
    try: output.chmod(0o600)
    except OSError: pass
    print('Created admin.generated.sql. Run as EDUSPHERE_OWNER; delete the generated file afterwards. Do not commit it.')

if __name__ == '__main__': main()
