"""Bounded format screening, never execute or extract uploaded submissions.
Not malware scanning. Source code and documents remain untrusted attachments.
"""
import io
import stat
import zipfile
import zlib
from pathlib import PurePosixPath
from core.exceptions import ValidationError
from core.security_events import security_event

MAX_ARCHIVE_ENTRIES=512
MAX_EXPANDED=32*1024*1024
ARCHIVES={'.zip','.docx','.odt'}


def inspect_upload(suffix,body):
    try:
        if suffix=='.pdf':
            if not body.startswith(b'%PDF-') or b'%%EOF' not in body[-2048:]:raise ValueError()
        elif suffix in ARCHIVES:
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                entries=archive.infolist()
                if not entries or len(entries)>MAX_ARCHIVE_ENTRIES:raise ValueError()
                total=0;seen=set()
                for entry in entries:
                    name=entry.orig_filename
                    path=PurePosixPath(name)
                    norm=name.rstrip('/').casefold()
                    mode=stat.S_IFMT(entry.external_attr>>16)
                    if (not norm or name.startswith('/') or '\\' in name or ':' in name or '\x00' in name
                        or any(part in ('','.','..') for part in name.rstrip('/').split('/')) or path.is_absolute()
                        or norm in seen or entry.flag_bits&1 or mode not in (0,stat.S_IFREG,stat.S_IFDIR)
                        or entry.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
                        raise ValueError()
                    seen.add(norm);total+=entry.file_size
                    if total>MAX_EXPANDED or entry.file_size>max(1024*1024,200*entry.compress_size):raise ValueError()
                # Verify bounded member data and CRC, not only directory metadata.
                if archive.testzip() is not None:raise ValueError()
                if suffix=='.docx' and not {'[content_types].xml','word/document.xml'}<=seen:raise ValueError()
                if suffix=='.odt' and not {'mimetype','content.xml'}<=seen:raise ValueError()
        else:
            text=body.decode('utf-8-sig',errors='strict')
            if '\x00' in text or any(ord(c)<32 and c not in '\n\r\t\f' for c in text):raise ValueError()
    except (ValueError,UnicodeError,zipfile.BadZipFile,zlib.error,EOFError,NotImplementedError,RuntimeError,OverflowError):
        security_event('upload_rejected')
        raise ValidationError('File content does not match the supported format or archive safety limits.') from None
