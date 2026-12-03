"""Validate assignment text, source and file submissions before Oracle storage.

Never render files inline. Files are retrieved only through authenticated download,
with a forced attachment disposition and no content sniffing.
"""
import os
import re
from pathlib import PurePath
from core.exceptions import ValidationError

MAX_TEXT_BYTES = 40_000
MAX_FILE_BYTES = 4 * 1024 * 1024  # 4 MiB per file; bounded Oracle BLOB and HTTP payload
ALLOWED_FILE_EXTENSIONS = frozenset({
    '.pdf', '.txt', '.md', '.csv', '.json', '.docx', '.odt',
    '.py', '.c', '.h', '.cpp', '.hpp', '.java', '.js', '.go', '.rb', '.php', '.pl', '.ipynb',
    '.html', '.htm', '.css', '.ts', '.tsx', '.jsx', '.mjs', '.zip',
})


def prepare_submission(kind, content=None, language=None, uploaded_file=None):
    kind = str(kind or '').upper()
    if kind not in {'TEXT', 'CODE', 'FILE'}:
        raise ValidationError('Choose text, code, or file upload for your submission.')
    if kind in {'TEXT', 'CODE'}:
        if uploaded_file is not None or not isinstance(content, str) or not content.strip():
            raise ValidationError('Enter non-empty text or code; do not attach a file to this mode.')
        if len(content.encode('utf-8')) > MAX_TEXT_BYTES:
            raise ValidationError('Text/code submissions are limited to 40 KB UTF-8.')
        if kind == 'CODE':
            from quiz.coding_judge import LANGUAGES
            if language not in LANGUAGES:
                raise ValidationError('Select one of the supported programming languages.')
        elif language not in (None, ''):
            raise ValidationError('Text submissions must not specify a programming language.')
        return {'kind': kind, 'content': content,
                'language': language if kind == 'CODE' else None,
                'file_bytes': None, 'file_name': None, 'file_mime': None}
    if content not in (None, '') or language not in (None, '') or uploaded_file is None:
        raise ValidationError('Upload one file without supplying text or code.')
    if getattr(uploaded_file, 'size', MAX_FILE_BYTES + 1) > MAX_FILE_BYTES:
        raise ValidationError('Files must not exceed 4 MiB.')
    raw_name = str(getattr(uploaded_file, 'name', ''))
    if not raw_name or '/' in raw_name or '\\' in raw_name or len(raw_name) > 255:
        raise ValidationError('Invalid file name.')
    suffix = os.path.splitext(raw_name.lower())[1]
    if suffix not in ALLOWED_FILE_EXTENSIONS or not re.fullmatch(r'[\w.() +\-]+', raw_name, re.UNICODE):
        raise ValidationError('Unsupported file type or file name.')
    chunks = []
    size = 0
    for chunk in uploaded_file.chunks():
        size += len(chunk)
        if size > MAX_FILE_BYTES:
            raise ValidationError('Files must not exceed 4 MiB.')
        chunks.append(chunk)
    if not size:
        raise ValidationError('Uploaded file is empty.')
    body=b''.join(chunks)
    from .upload_policy import inspect_upload
    inspect_upload(suffix,body)
    from .quarantine import scan_before_storage
    scan_before_storage(body)
    mime = 'application/octet-stream'  # Force browser download; never trust client MIME.
    return {'kind': 'FILE', 'content': None, 'language': None,
            'file_bytes': body, 'file_name': raw_name, 'file_mime': mime}
