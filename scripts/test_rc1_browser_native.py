"""Opt-in, loopback-only browser smoke gate. Uses a dedicated staging login.
No academic writes, screenshots, token dumps, or credential logging. Login/logout
create/revoke normal sessions. Playwright and its Chromium browser are optional.
"""
import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROUTES = {
    'STUDENT': ('/student/dashboard','/student/planner','/student/performance','/profile','/web-studio'),
    'INSTRUCTOR': ('/instructor/dashboard','/instructor/grading-center','/question-bank','/profile','/web-studio'),
    'ADMIN': ('/admin/dashboard','/admin/reports','/admin/readiness','/profile','/web-studio'),
}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',default='http://localhost:5173')
    p.add_argument('--role',choices=ROUTES,required=True)
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--confirm-staging',action='store_true')
    p.add_argument('--offering-id',type=int,help='Optional authorized staging course; opens read-only course overview.')
    a=p.parse_args();url=urlsplit(a.base)
    if not a.confirm_staging or url.scheme!='http' or url.hostname not in ('localhost','127.0.0.1','::1') or url.username or url.password or url.path not in ('','/') or url.query or url.fragment:
        p.error('Explicit staging confirmation and loopback HTTP origin required.')
    if a.report.exists():p.error('Report already exists; use a fresh filename.')
    if a.offering_id is not None and not 1<=a.offering_id<=2147483647:p.error('Invalid course offering ID.')
    try:from playwright.sync_api import sync_playwright
    except ImportError:p.error('Install optional Playwright and Chromium in a separate test environment first.')
    username=os.environ.get('ATLAS_SMOKE_USERNAME') or input('Staging username: ').strip()
    password=os.environ.get('ATLAS_SMOKE_PASSWORD') or getpass.getpass('Staging password: ')
    if not username or not password:p.error('Staging credentials required.')
    base=a.base.rstrip('/');checks=[];errors=[]
    def record(name,ok):checks.append({'scenario':name,'pass_':bool(ok)});print(('PASS: ' if ok else 'FAIL: ')+name,flush=True)
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            context=browser.new_context(viewport={'width':1280,'height':800})
            page=context.new_page();page.set_default_timeout(30000)
            # Count exceptions without recording potentially private error content or URLs.
            page.on('pageerror',lambda _:errors.append(1))
            page.goto(base+'/login',wait_until='domcontentloaded')
            page.locator('#username').fill(username);page.locator('#password').fill(password)
            if a.role=='ADMIN' and page.locator('#otp').count():
                code=getpass.getpass('Administrator MFA code (blank if disabled): ')
                if code:page.locator('#otp').fill(code)
            page.locator('button[type=submit]').click();page.wait_for_url(base+ROUTES[a.role][0])
            page.locator('main#edusphere-main-content').wait_for(state='visible');record('Role-specific sign-in',True)
            targets=list(ROUTES[a.role])
            if a.offering_id:targets.append('/offerings/'+str(a.offering_id))
            for width in (1280,390):
                page.set_viewport_size({'width':width,'height':800})
                for path in targets:
                    before=len(errors)
                    page.goto(base+path,wait_until='domcontentloaded')
                    main=page.locator('main#edusphere-main-content');main.wait_for(state='visible')
                    # Wait for normal loading indicators to settle; no idle/network tracing.
                    page.wait_for_function("() => !document.querySelector('main [aria-busy=true]')",timeout=30000)
                    exact=urlsplit(page.url).path==path
                    bounds=page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2')
                    record(f'{width}px {path}',exact and bounds and len(errors)==before and main.inner_text().strip()!='')
            denied='/student/dashboard' if a.role!='STUDENT' else '/admin/dashboard'
            page.goto(base+denied,wait_until='domcontentloaded')
            page.wait_for_function('(path) => location.pathname !== path',arg=denied,timeout=30000)
            record('Other-role dashboard navigation denied',urlsplit(page.url).path!=denied)
            page.set_viewport_size({'width':1280,'height':800})
            page.goto(base+ROUTES[a.role][0]);page.locator('main#edusphere-main-content').wait_for(state='visible')
            page.keyboard.press('Tab')
            record('Keyboard focus is on an interactive element',page.evaluate("() => {const e=document.activeElement; return !!e && e!==document.body && (e.tabIndex>=0 || e.matches('a,button,input,select,textarea'))}"))
            page.get_by_role('button',name='Sign out',exact=True).click();page.wait_for_url(base+'/login')
            record('Sign out returns to login',True)
            context.close();browser.close()
    except Exception as exc:
        # Deliberately omit exception text: Playwright logs may contain typed secrets.
        checks.append({'scenario':'Browser gate interrupted','pass_':False,'error_type':type(exc).__name__});print('FAIL: Browser gate interrupted; inspect the staging application locally.')
    passed=bool(checks) and all(c['pass_'] for c in checks)
    a.report.write_text(json.dumps({'status':'PASS' if passed else 'FAIL','role':a.role,'results':checks,'page_error_count':len(errors),'scope':'Read/navigation smoke only; academic write and complete accessibility tests not run.'},indent=2),encoding='utf-8')
    return int(not passed)

if __name__=='__main__':sys.exit(main())
