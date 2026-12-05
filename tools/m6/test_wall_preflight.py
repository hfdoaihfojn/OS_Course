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

    def test_historical_wrong_stream_and_preserved_stop(self):
        import json
        from pathlib import Path
        root=Path(__file__).resolve().parents[2]
        rows=list(map(json.loads,(root/"docs/evidence/m6/e0-e6/run-01/events.jsonl").read_bytes().splitlines()))
        proxies=[r for r in rows if r["kind"]=="proxy"]
        self.assertEqual(13,len(proxies))
        for row in proxies:
            with self.assertRaisesRegex(ValueError,"negotiated resolution"):
                geometry(row)
        self.assertEqual(["NO_FACE","POOR_GEOMETRY"],[r["summary"] for r in rows if r.get("state")=="CAMERA_RESULT"])

    def test_sealed_wall_stop_preserves_physical_proof(self):
        from audit_wall_preflight import audit,inspect
        from pathlib import Path
        root=Path(__file__).resolve().parents[2]
        directory,=(root/"docs/evidence/m6/camera-preflight/device-01").glob("preflight-*")
        partial=inspect(directory)
        self.assertEqual((2,2,[14]),(partial["dispatch"],partial["physical"],partial["cancelled"]))
        self.assertEqual({1:"THREE_MODELS_RAN",14:"THREE_MODELS_RAN"},partial["outcomes"])
        with self.assertRaisesRegex(ValueError,"strict wall gate"):
            audit(directory)

    def test_wall_output_gate(self):
        from audit_wall_preflight import wall_gate
        outcomes={i:"NO_FACE" for i in range(3)}
        wall_gate(dict(results=3,outcomes=outcomes))
        for status in ("POOR_GEOMETRY","SMALL_FACE","MULTIPLE_FACES","THREE_MODELS_RAN","MODEL_ERROR"):
            with self.subTest(status=status),self.assertRaisesRegex(ValueError,"strict wall gate"):
                wall_gate(dict(results=3,outcomes=outcomes|{3:status}))
