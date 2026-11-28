import unittest
from test_phase41_combined import Repo, ADMIN, STUDENT, no_policy
from academics.registration_extension import admin_queue,student_queue
from administration.semester_planner_policy import analyze_offerings
from test_phase17_semester_planner import row
from core.exceptions import PermissionDeniedError
class QueuePreview(unittest.TestCase):
    def setUp(self):
        self.r=Repo();self.r.targets[3]['occupied']=20
    def preview(self):return admin_queue(ADMIN,3,self.r,policy=no_policy)
    def join(self):student_queue(STUDENT,3,self.r,no_policy,'join')
    def test_empty(self):self.assertEqual(self.preview()['allocation_preview'],'EMPTY')
    def test_full(self):
        self.join();p=self.preview();self.assertEqual((p['available'],p['allocation_preview']),(0,'FULL'))
    def test_eligible_no_writes(self):
        self.join();self.r.targets[3]['occupied']=19;before=list(self.r.writes)
        p=self.preview();self.assertEqual(p['allocation_preview'],'HEAD_ELIGIBLE_PREVIEW');self.assertEqual(p['available'],1);self.assertEqual(self.r.writes,before);self.assertFalse(self.r.hist)
    def test_blocked_hold(self):
        self.join();self.r.targets[3]['occupied']=19
        p=admin_queue(ADMIN,3,self.r,policy=lambda t,s:{'_registration_hold':True});self.assertEqual(p['allocation_preview'],'HEAD_BLOCKED')
    def test_closed(self):
        self.join();self.r.targets[3].update(occupied=19,window_status='CLOSED');self.assertEqual(self.preview()['allocation_preview'],'CLOSED')
    def test_scope(self):
        with self.assertRaises(PermissionDeniedError):admin_queue(STUDENT,3,self.r,policy=no_policy)
    def test_no_policy_not_authorized_preview(self):
        self.join();self.r.targets[3]['occupied']=19;self.assertEqual(admin_queue(ADMIN,3,self.r)['allocation_preview'],'REVIEW_REQUIRED')
class SlotReview(unittest.TestCase):
    def test_invalid_clock(self):
        for start,end in [('25:00','26:00'),('09:60','10:00'),('aa:aa','zz:zz')]:
            self.assertEqual(analyze_offerings([row(1,start_time=start,end_time=end)])[0]['kind'],'INCOMPLETE_SLOT')
    def test_invalid_day(self):self.assertEqual(analyze_offerings([row(1,slot_day='FUNDAY')])[0]['kind'],'INCOMPLETE_SLOT')
    def test_completed_occupancy(self):self.assertEqual(analyze_offerings([row(1,capacity=6,enrolled_count=5,completed_count=2)])[0]['kind'],'OVER_CAPACITY')
