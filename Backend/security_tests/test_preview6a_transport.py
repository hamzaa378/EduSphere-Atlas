"""Portable response-envelope tests; no real Django or Oracle required."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

class Response:
    def __init__(self, data, status, headers):
        self.data, self.status_code, self.headers = data, status, headers

class ResponseProtocol(unittest.TestCase):
    def setUp(self):
        rest = types.ModuleType('rest_framework')
        rest.status = types.SimpleNamespace(HTTP_409_CONFLICT=409)
        views = types.ModuleType('rest_framework.views')
        views.exception_handler = lambda exc, context: context['response']
        responses = types.ModuleType('core.responses')
        responses.error_response = lambda **kw: Response(kw, kw['status_code'], {})
        with patch.dict(sys.modules, {'rest_framework':rest, 'rest_framework.views':views, 'core.responses':responses}):
            spec=importlib.util.spec_from_file_location('preview6a_handler',Path(__file__).resolve().parents[1]/'core/exception_handler.py')
            self.handler=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.handler)
    def test_authentication_header_preserved(self):
        original=Response({'detail':'Expired'},401,{'WWW-Authenticate':'Bearer'})
        result=self.handler.edusphere_exception_handler(ValueError(), {'response':original})
        self.assertIs(result,original)
        self.assertEqual(result.headers['WWW-Authenticate'],'Bearer')
        self.assertEqual(result.status_code,401)
        self.assertEqual(result.data,{'success':False,'message':'Expired','error_code':'ValueError'})
    def test_throttle_header_preserved(self):
        original=Response({'detail':'Slow down'},429,{'Retry-After':'30'})
        result=self.handler.edusphere_exception_handler(ValueError(),{'response':original})
        self.assertIs(result,original)
        self.assertEqual(result.headers,{'Retry-After':'30'})
        self.assertEqual(result.status_code,429)
    def test_validation_envelope_unchanged(self):
        original=Response({'title':['Required','Invalid']},400,{})
        result=self.handler.edusphere_exception_handler(ValueError(),{'response':original})
        self.assertEqual(result.data,{'success':False,'message':'title: Required; Invalid','error_code':'ValueError'})
    def test_unhandled_still_delegates(self):
        with patch.object(self.handler.logger,'exception'):
            self.assertIsNone(self.handler.edusphere_exception_handler(ValueError(),{'response':None}))

    def test_grading_conflict_http_409(self):
        result=self.handler.edusphere_exception_handler(self.handler.GradingConflictError('Reload grade.'),{})
        self.assertEqual(result.status_code,409)
        self.assertEqual(result.data['error_code'],'GradingConflictError')
