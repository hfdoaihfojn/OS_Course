import json
import tempfile
import unittest
from pathlib import Path
from audit_fixed_rotation import verify


class FixedRotationTest(unittest.TestCase):
    def verify_case(self, mutation=None):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            for run,count in ((1,2),(2,1)):
                rows=[]
                for b in range(count):
                    tag=dict(bind=b,session=f"{run}-{b}")
                    rows.append(tag|dict(kind="before_bind",pid=run,expected=0,target=1,sensor_at_0=270,ns=0))
                    for i in range(1,41):
                        rows.append(tag|dict(kind="frame",n=i,rotation=0,width=640,height=480,full_crop_yuv=True,ns=i))
                    rows.append(tag|dict(kind="closed",frames=40,closed=40))
                if mutation and run==2:
                    mutation(rows)
                (root/f"timeline-{run}-test.json").write_text(json.dumps(rows))
            return verify(root)

    def test_all_frames(self):
        self.assertEqual(120,sum(r["closed"] for r in self.verify_case()))

    def test_first_frame_and_close(self):
        for change in (lambda r:r[1].update(rotation=270),lambda r:r[-1].update(closed=39),
                       lambda r:r[0].update(pid=1),lambda r:r[1].update(n=2)):
            with self.assertRaises(ValueError):
                self.verify_case(change)
