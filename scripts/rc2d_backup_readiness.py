"""Read-only checksum/ZIP CRC check for explicitly selected backup artifacts.
Does not inspect secrets, create a database backup or restore any files.
"""
import argparse,hashlib,json,zipfile
from pathlib import Path


def verify(path, expected):
    path=Path(path)
    with path.open('rb') as stream:
        digest=hashlib.file_digest(stream,'sha256').hexdigest()
    if digest!=expected.lower():raise ValueError('Backup SHA256 mismatch.')
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or z.testzip() is not None:raise ValueError('Backup archive integrity failed.')
        return {'status':'PASS','sha256':digest,'members':len(names),'bytes':path.stat().st_size,'note':'Byte integrity only. Restore and Oracle recovery not verified.'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('--sha256',required=True);args=p.parse_args()
    print(json.dumps(verify(args.archive,args.sha256),indent=2))
