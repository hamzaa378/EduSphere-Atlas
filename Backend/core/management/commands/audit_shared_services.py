"""Explicit read-only native Redis checks; never display URLs or raw INFO."""
import json
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from core.judge_capacity import _client
from core.rc3g3_infrastructure import redis_configuration,redis_probe

class Command(BaseCommand):
    def add_arguments(self,p):p.add_argument('--confirm-native-probe',action='store_true')
    def handle(self,*args,**o):
        if not o['confirm_native_probe']:raise CommandError('Explicit native probe confirmation required.')
        results={}
        for label,key in [('authentication','AUTH_REDIS_URL'),('judge','QUIZ_JUDGE_REDIS_URL')]:
            url=getattr(settings,key,'');row=redis_configuration(url)
            if url and row['state']=='configured':
                client=None
                try:client=_client(url);row['native']=redis_probe(client)
                except Exception:row['native']={'status':'unavailable'}
                finally:
                    if client is not None:
                        try:client.close()
                        except Exception:pass
            results[label]=row
        self.stdout.write(json.dumps(results,indent=2))
        if any(r['state']=='review' or r.get('native',{}).get('status') not in (None,'metadata_match') for r in results.values()):raise CommandError('Shared service review required.')
