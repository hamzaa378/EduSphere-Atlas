"""Coverage of recorded component marks, not official grades or submissions."""

def coverage(components, students):
    rows = {int(c['component_id']): {'component_id': int(c['component_id']),
        'component_name': str(c['component_name']), 'component_type': str(c['component_type']),
        'recorded': 0, 'missing': 0} for c in components}
    if len(rows) != len(components):
        raise ValueError('Duplicate grading component.')
    missing_students = 0
    no_marks = 0
    for s in students:
        seen = set()
        missing = recorded = 0
        for c in s['components']:
            cid = int(c['component_id'])
            if cid not in rows or cid in seen or type(c['has_mark']) is not bool:
                raise ValueError('Inconsistent gradebook coverage.')
            seen.add(cid)
            key = 'recorded' if c['has_mark'] else 'missing'
            rows[cid][key] += 1
            recorded += int(c['has_mark'])
            missing += int(not c['has_mark'])
        if seen != set(rows):
            raise ValueError('Incomplete component projection.')
        missing_students += int(missing > 0)
        no_marks += int(bool(rows) and recorded == 0)
    return {'enrollments': len(students), 'component_count': len(rows),
            'enrollments_with_missing': missing_students, 'enrollments_without_marks': no_marks,
            'recorded_cells': sum(c['recorded'] for c in rows.values()),
            'missing_cells': sum(c['missing'] for c in rows.values()),
            'components': list(rows.values()),
            'note': 'Missing means no recorded mark, including zero-weight components; not necessarily overdue. A recorded zero is a mark.'}
