"""Completion evidence and next steps, scoped to the existing authorized path."""
def progress_details(path):
    modules = path['modules']
    partial = bool(path.get('modules_truncated') or path.get('lessons_truncated'))
    counts = dict(complete=0, in_progress=0, not_started=0, locked=0, empty=0, incomplete=0)
    next_lessons = []
    accessible = done = 0
    for module in modules:
        lessons = module['lessons']
        n = sum(bool(item.get('completed')) for item in lessons)
        if module.get('locked'):
            state = 'locked'
        elif module.get('lessons_truncated'):
            state = 'incomplete'
        elif not lessons:
            state = 'empty'
        elif n == len(lessons):
            state = 'complete'
        elif n:
            state = 'in_progress'
        else:
            state = 'not_started'
        counts[state] += 1
        if not module.get('locked'):
            accessible += len(lessons); done += n
            if not module.get('lessons_truncated'):
                lesson = next((l for l in lessons if not l.get('completed')), None)
                if lesson is not None and len(next_lessons) < 5:
                    next_lessons.append({'module_id': int(module['module_id']), 'lesson_id': int(lesson['lesson_id']), 'title': str(lesson.get('title') or ''), 'reason': 'Next unfinished available lesson in this module'})
        module['progress_state'] = state
    return {'module_counts': counts, 'accessible_lessons': accessible, 'accessible_completed': done,
            'complete': bool(modules and not partial and counts['complete']==len(modules)),
            'partial':partial, 'next_lessons':next_lessons,
            'note':'Self-reported completion, not mastery or grades. Recommendations follow currently available lessons.'}
