import unittest
from formal_window import camera_metrics

class FormalWindowTests(unittest.TestCase):
    def data(self):
        proxy=dict(frame=1,callback_ns=10,close_ns=16,ns=20,outcome="OFFERED",close="ok",raw_w=640,raw_h=480,rotation=270)
        offer=dict(frame=1,epoch=1,camera_session="cam",sensor_ns=3,callback_ns=10,convert_start=12,convert_end=15)
        ph=dict(CAMERA_OFFER=offer,QUEUED=dict(ns=17),CAMERA_RESULT=dict(summary="NO_FACE"),UI_APPLIED=dict(ns=27),
                SENT=dict(sent_ns=20),REMOTE_ACCEPTED=dict(remote_ns=21),REMOTE_RELEASED=dict(remote_ns=28),
                PHYSICAL_RELEASED=dict(ns=29),REMOTE_STAGES=dict(digest='{"ort_scrfd_500m_kps":[22,25]}'))
        resource=dict(cpu_pct=1.,pss_kib=1024,threads=2,fd=3)
        samples=[dict(ns=t,low=False,thermal=0,main_proc=resource,service_proc=resource) for t in (20,21,22)]
        return [[],[proxy],samples,{1:ph},{1},10,30,"wall"]

    def test_wall(self):
        self.assertEqual(camera_metrics(*self.data())["durations"]["callback_to_ui_ms"]["mean"],17/1e6)
    def test_release_after_enqueue(self):
        args=self.data();args[1][0]["close_ns"]=19
        with self.assertRaises(ValueError):camera_metrics(*args)
    def test_frame_alias(self):
        args=self.data();args[3][2]=args[3][1]
        with self.assertRaises(ValueError):camera_metrics(*args)
    def test_no_face_and_combined(self):
        args=self.data();args[-1]="combined"
        with self.assertRaises(ValueError):camera_metrics(*args)
    def test_insufficient_resources(self):
        args=self.data();args[2].pop()
        with self.assertRaises(ValueError):camera_metrics(*args)
