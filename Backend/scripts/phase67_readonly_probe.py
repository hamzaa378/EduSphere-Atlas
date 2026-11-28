"""Stage31 projection and query smoke; no mutation or personal records printed."""
import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django;django.setup()
    from academic_suite.phase67_repository import OracleEvidence
    from insights.phase67_repository import OracleBookmarks
    from insights.phase64_productivity import resource_library
    from types import SimpleNamespace
    from database.connection import close_thread_connection
    try:
        # Impossible keys exercise actual prepared SQL without private data.
        OracleEvidence().evidence(0,0,0)
        OracleBookmarks().exists(0,0);OracleBookmarks().count(0)
        # Admin report projection is synthetic only; no returned records printed.
        resource_library(SimpleNamespace(role='ADMIN',user_id=2147483647),before=1,bookmarks_enabled=True,saved_only=True)
        print('PASS: Phase67 evidence and bookmark read-only SQL probes. No write acceptance.')
        return 0
    except Exception as exc:
        import re,traceback
        print('REVIEW: Phase67 probe failed:',type(exc).__name__)
        for e in (exc,exc.__cause__):
            if e is not None:
                print('Oracle codes:',re.findall(r'ORA-\d{5}',str(e)))
                for f in traceback.extract_tb(e.__traceback__):print(Path(f.filename).name,f.lineno,f.name)
        return 1
    finally:close_thread_connection()
if __name__=='__main__':sys.exit(main())
