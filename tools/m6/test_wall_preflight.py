import unittest
from audit_wall_preflight import geometry


class ProxyConfigurationTest(unittest.TestCase):
    def setUp(self):
        self.row=dict(raw_w=640,raw_h=480,format=35,crop=[0,0,640,480],rotation=180,row_strides=[640,640,640],pixel_strides=[1,2,2],rgb_w=640,rgb_h=480,rgb_bytes=921600,capacity=2764800)

    def test_exact(self):
        self.assertEqual(geometry(self.row)[:3],(640,480,180))

    def test_rejections(self):
        for change in [dict(raw_w=960,raw_h=720),dict(crop=[1,0,641,480]),dict(rgb_bytes=2764801),dict(rotation=90),dict(capacity=123),dict(format=17)]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                geometry(self.row|change)

    def test_cropped_quarter_turn(self):
        geometry(self.row|dict(crop=[0,0,600,470],rgb_w=470,rgb_h=600,rgb_bytes=846000,rotation=90))
