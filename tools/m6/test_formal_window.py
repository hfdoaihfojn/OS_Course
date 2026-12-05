import unittest
from formal_window import camera_metrics

class FormalWindowTests(unittest.TestCase):
    def data(self):
        proxy=dict(frame=1,callback_ns=10,close_ns=16,ns=20,outcome="OFFERED",close="ok",raw_w=640,raw_h=480,rotation=270)
        proxy.update(format=35,crop=[0,0,640,480],row_strides=[640]*3,pixel_strides=[1,2,2],
                     capacity=2764800,rgb_w=480,rgb_h=640,rgb_bytes=921600,camera_session="cam",epoch=1)
        offer=dict(width=480,height=640,frame=1,epoch=1,camera_session="cam",sensor_ns=3,callback_ns=10,convert_start=12,convert_end=15)
        ph=dict(CAMERA_OFFER=offer,QUEUED=dict(ns=17),CAMERA_RESULT=dict(summary="NO_FACE"),UI_APPLIED=dict(ns=27),
                SENT=dict(sent_ns=20,length=921600),REMOTE_ACCEPTED=dict(remote_ns=21),REMOTE_RELEASED=dict(remote_ns=28),
                PHYSICAL_RELEASED=dict(ns=29),REMOTE_STAGES=dict(digest='{"ort_scrfd_500m_kps":[22,25]}'))
        resource=dict(cpu_pct=1.,pss_kib=1024,threads=2,fd=3)
        samples=[dict(ns=t,low=False,thermal=0,main_proc=resource,service_proc=resource) for t in (20,21,22)]
        return [[],[proxy],samples,{1:ph},{1},10,30,"wall",270]

    def test_wall(self):
        self.assertEqual(camera_metrics(*self.data())["durations"]["callback_to_ui_ms"]["mean"],17/1e6)
    def test_release_after_enqueue(self):
        args=self.data();args[1][0]["close_ns"]=19
        with self.assertRaises(ValueError):camera_metrics(*args)
    def test_frame_alias(self):
        args=self.data();args[3][2]=args[3][1]
        with self.assertRaises(ValueError):camera_metrics(*args)
    def test_no_face_and_combined(self):
        args=self.data();args[-2]="combined"
        with self.assertRaises(ValueError):camera_metrics(*args)
    def test_insufficient_resources(self):
        args=self.data();args[2].pop()
        with self.assertRaises(ValueError):camera_metrics(*args)

    def test_wrong_orientation_or_crop(self):
        for changes in [dict(rotation=0),dict(raw_w=960,raw_h=720),dict(crop=[0,0,638,480]),dict(epoch=2)]:
            args=self.data();args[1][0].update(changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):camera_metrics(*args)

    def test_remote_outcome_during_drain(self):
        args=self.data()
        del args[3][1]["CAMERA_RESULT"]
        args[3][1]["REMOTE_RESULT"]=dict(digest="POOR_GEOMETRY")
        with self.assertRaisesRegex(ValueError,"remote scene result"):camera_metrics(*args)

    def test_combined_uses_fixture_payload(self):
        args=self.data();args[-2]="combined"
        ph=args[3][1]
        ph["CAMERA_OFFER"].update(width=320,height=240)
        ph["CAMERA_RESULT"]["summary"]="THREE_MODELS_RAN"
        ph["SENT"]["length"]=230400
        camera_metrics(*args)
        ph["SENT"]["length"]=921600
        with self.assertRaisesRegex(ValueError,"shared payload length"):camera_metrics(*args)
