"""Pure read-only course-delivery checks, no database changes."""
from datetime import datetime


def locked_modules(modules):
    by_id = {int(m['module_id']): m for m in modules}
    result = {}
    visiting = set()

    def locked(mid):
        if mid in result:
            return result[mid]
        if mid in visiting or mid not in by_id:
            return True
        visiting.add(mid)
        m = by_id[mid]
        raw = m.get('prerequisite_module_id')
        value = False
        if raw is not None:
            parent = by_id.get(int(raw))
            value = (not parent or locked(int(raw)) or parent.get('lessons_truncated') or not parent.get('lessons') or
                     any(not item.get('completed') for item in parent['lessons']))
        visiting.remove(mid)
        result[mid] = bool(value)
        return result[mid]

    return {mid for mid in by_id if locked(mid)}


def summarize_path(path, now=None):
    """Staff advisory only; no lesson body, URLs, identities or grades in output."""
    now = now or datetime.now()
    modules = path.get('modules', [])
    known = {int(m['module_id']): m for m in modules}
    findings = []
    totals = dict(modules=len(modules), published=0, drafts=0, scheduled=0, lessons=0, modules_needing_review=0)
    for m in modules:
        mid = int(m['module_id'])
        lessons = m.get('lessons', [])
        status = m.get('status')
        issues = []
        totals['lessons'] += len(lessons)
        if status == 'PUBLISHED':
            totals['published'] += 1
            if m.get('publish_at') is not None:
                try:
                    date = m['publish_at'] if isinstance(m['publish_at'], datetime) else datetime.fromisoformat(str(m['publish_at']))
                    if date > now:
                        totals['scheduled'] += 1
                except (ValueError, TypeError):
                    issues.append('Review the scheduled release time.')
        elif status == 'DRAFT':
            totals['drafts'] += 1
        else:
            issues.append('Review the module status.')
        if m.get('lessons_truncated'):
            issues.append('Lesson list is incomplete; verify the full module before publication.')
        elif not lessons:
            issues.append('Add at least one lesson.')
        if not str(m.get('outcome_label') or '').strip():
            issues.append('Consider adding a learning outcome.')
        if m.get('prerequisite_module_id') is not None and int(m['prerequisite_module_id']) not in known:
            issues.append('Prerequisite is outside the returned path; review its configuration.')
        elif m.get('prerequisite_module_id') is not None:
            parent = known[int(m['prerequisite_module_id'])]
            if parent.get('status') == 'DRAFT' and status == 'PUBLISHED':
                issues.append('Published module depends on a draft prerequisite.')
            if parent.get('lessons_truncated'):
                issues.append('Prerequisite lesson coverage is incomplete.')
            if parent.get('sort_order') is not None and m.get('sort_order') is not None and int(parent['sort_order']) >= int(m['sort_order']):
                issues.append('Prerequisite is not earlier in the learning path.')
        blank = sum(not str(l.get('body') or '').strip() and not str(l.get('resource_path') or '').strip() for l in lessons)
        if blank:
            issues.append(f'{blank} lesson(s) have neither content nor a linked activity.')
        if issues:
            totals['modules_needing_review'] += 1
        findings.append({'module_id': mid, 'title': str(m.get('title') or ''), 'status': status,
                         'lesson_count': len(lessons), 'issues': issues})
    return {'offering_id': path['offering_id'], 'totals': totals, 'modules': findings,
            'truncated': bool(path.get('modules_truncated') or path.get('lessons_truncated')),
            'note': 'Advisory checks on the returned learning path. Drafts and scheduled modules are not necessarily errors. No publication or grading changes are made.'}
