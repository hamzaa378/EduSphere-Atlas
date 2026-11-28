import unittest
from administration.semester_planner_policy import analyze_offerings, rollover_preview, _positive_id


def row(oid, **kwargs):
    base = dict(offering_id=oid,semester_id=1,course_id=100+oid,course_code=f'CS{oid}',course_name='Course',
                section_code='A',slot_day='MONDAY',start_time='09:00',end_time='10:00',
                capacity=20,enrolled_count=5,offering_status='OPEN',instructor_ids=[12])
    base.update(kwargs)
    return base


class SemesterPlannerPolicyTests(unittest.TestCase):
    def test_shared_instructor_overlapping_times_is_flagged(self):
        flags=analyze_offerings([row(1),row(2,start_time='09:30',end_time='10:30')])
        self.assertEqual([f['kind'] for f in flags], ['INSTRUCTOR_CLASH'])

    def test_touching_endpoints_do_not_overlap(self):
        self.assertEqual(analyze_offerings([row(1),row(2,start_time='10:00',end_time='11:00')]), [])

    def test_separate_semesters_and_canceled_classes_do_not_clash(self):
        self.assertEqual(analyze_offerings([row(1),row(2,semester_id=2),row(3,offering_status='CANCELLED')]), [])

    def test_section_overlap_without_common_instructor(self):
        flags=analyze_offerings([row(1),row(2,course_id=101,instructor_ids=[13],start_time='09:15')])
        self.assertEqual(flags[0]['kind'], 'SECTION_CLASH')

    def test_capacity_missing_instructor_and_missing_slot(self):
        flags=analyze_offerings([row(1,capacity=5,enrolled_count=10,slot_day=None,instructor_ids=[])])
        self.assertEqual({f['kind'] for f in flags},{'OVER_CAPACITY','NO_INSTRUCTOR','INCOMPLETE_SLOT'})

    def test_rollover_marks_target_duplicates_and_missing_schedule(self):
        rows=[row(1),row(2,slot_day=None),row(3,semester_id=2,course_id=101),row(4,semester_id=1,offering_status='CANCELLED')]
        proposal=rollover_preview(rows,1,2)
        self.assertEqual(len(proposal),2)
        self.assertEqual(proposal[0]['review_status'],'ALREADY_PRESENT')
        self.assertEqual(proposal[1]['review_status'],'NEEDS_SCHEDULE')
        self.assertNotIn('enrolled_count',proposal[0])
        self.assertEqual(proposal[0]['proposed_status'],'PLANNED')

    def test_same_term_and_invalid_ids_rejected(self):
        for val in ['0','abc','1.5',True,-1]:
            with self.assertRaises(ValueError): _positive_id(val,'Term')
        with self.assertRaises(ValueError): rollover_preview([],1,1)

    def test_bound_rejects_oversized_offer_inventory(self):
        with self.assertRaises(ValueError): analyze_offerings([row(i) for i in range(1501)])

if __name__=='__main__': unittest.main()
