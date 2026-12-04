"""Fixed trusted fixture only, not a new grading mode."""
from django.core.management.base import BaseCommand, CommandError
from quiz.rc3c_function_candidate import prepare, parse_result
from quiz.coding_judge import run_custom_code


class Command(BaseCommand):
    help='Rehearse the experimental JavaScript function adapter on the standard Docker judge.'
    def add_arguments(self,parser):
        parser.add_argument('--confirm-fixed-fixtures',action='store_true')
    def handle(self,*args,**options):
        if not options['confirm_fixed_fixtures']:raise CommandError('Explicit fixed-fixture confirmation required.')
        examples=[('module.exports={solve:(a,b)=>a+b};','[3,4]','7'),
                  ('module.exports={solve:(a,b)=>({sum:a+b,values:[a,b]})};','[2,5]','{"sum":7,"values":[2,5]}')]
        for source,stdin,expected in examples:
            payload=prepare('solve',['a','b'],source,stdin)
            actual=parse_result(run_custom_code(payload['language'],payload['code'],payload['input'],runtime_profile='standard'))
            if actual!=expected:raise CommandError('JavaScript fixed fixture mismatch.')
        self.stdout.write('PASS: 2 JavaScript candidate fixtures; official grading remains unchanged.')
