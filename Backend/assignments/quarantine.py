"""Opt-in synchronous pre-storage quarantine. No retained rejected bytes.
Operator must configure a trusted local executable accepting one file path;
exit 0 means clean. No shell, original filename, credentials or captured output.
"""
import os
import subprocess
import tempfile
from threading import BoundedSemaphore
from pathlib import Path
from django.conf import settings
from core.exceptions import BusinessRuleError, ValidationError
from core.security_events import security_event


# Bound simultaneous scanner processes per backend process; no queued request pile-up.
_scan_slots=BoundedSemaphore(2)

def scan_before_storage(body):
    if not getattr(settings,'configured',True):return
    scanner=getattr(settings,'RC2D_UPLOAD_SCANNER','')
    required=getattr(settings,'RC2D_UPLOAD_SCAN_REQUIRED',False)
    if not scanner and not required:return
    if not _scan_slots.acquire(blocking=False):
        security_event('upload_rejected')
        raise BusinessRuleError('Attachment screening busy; no file was stored.')
    exe=Path(scanner)
    try:
        if not scanner or not exe.is_absolute() or not exe.is_file() or (os.name=='nt' and exe.suffix.lower()!='.exe'):raise OSError('scanner unavailable')
        with tempfile.TemporaryDirectory(prefix='atlas-quarantine-') as tmp:
            path=Path(tmp)/'submission.bin';path.write_bytes(body)
            # Minimal environment: scanner must not inherit .env credentials.
            env={k:os.environ[k] for k in ('PATH','SystemRoot','WINDIR','TEMP','TMP') if k in os.environ}
            result=subprocess.run([str(exe),str(path)],cwd=tmp,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15,check=False)
            if result.returncode==1:raise ValidationError('Attachment rejected by the configured security scanner.')
            if result.returncode!=0:raise OSError('scanner failed')
    except ValidationError:
        security_event('upload_rejected');raise
    except (OSError,subprocess.TimeoutExpired,ValueError):
        security_event('upload_rejected');raise BusinessRuleError('Attachment screening unavailable; no file was stored.') from None
    finally:_scan_slots.release()
