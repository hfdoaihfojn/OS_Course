import json
import unittest
from audit_request import stages
from request_trace import summarize

class RequestTests(unittest.TestCase):
    def fixture(self):
        template=dict(slot=1,generation=1,remote_tid=30)
        pairs={"pre_scrfd":[2,3],"ort_scrfd_500m_kps":[3,5],"decode_scrfd":[5,6]}
        return {"REMOTE_RUN_START":dict(template,remote_ns=1),"REMOTE_RESULT":dict(template,remote_ns=8),
                "REMOTE_STAGES":dict(template,remote_ns=7,digest=json.dumps(pairs)),"CAMERA_RESULT":{"summary":"NO_FACE"}}

    def test_skipped_model_is_absent(self):
        self.assertEqual(len(stages(self.fixture())),3)
    def test_wrong_generation(self):
        p=self.fixture();p["REMOTE_STAGES"]["generation"]=2
        with self.assertRaises(ValueError):stages(p)
    def test_missing_run(self):
        p=self.fixture();p["CAMERA_RESULT"]["summary"]="THREE_MODELS_RAN"
        with self.assertRaises(ValueError):stages(p)
    def test_overlap_and_cpu(self):
        p=dict(worker_ns=[10,30],worker_slices=[[5,15,1],[20,35,2]],binder=[],wakes=[])
        self.assertEqual(summarize(p)["worker_scheduled_ms"],15/1e6)
        p["worker_slices"][1][0]=14
        with self.assertRaises(ValueError):summarize(p)
