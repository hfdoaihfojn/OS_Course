"""Mutation checks use a temporary copy of the first direct-arm trial."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from e2_metrics import report


class E2EvidenceTest(unittest.TestCase):
    def setUp(self):
        source=Path(__file__).resolve().parents[2]/"docs/evidence/m6/e2-k90-v1"
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        for name in ("reference.json","freeze.json"):
            shutil.copy(source/name,root/name)
        self.d=root/"run-01"
        self.d.mkdir()
        for name in ("seal.json","samples.jsonl","events.jsonl","condition.json"):
            shutil.copy(source/"run-01"/name,self.d/name)

    def mutate(self,state,key,value):
        path=self.d/"events.jsonl"
        events=[json.loads(x) for x in path.read_bytes().splitlines()]
        next(r for r in events if r.get("state")==state)[key]=value
        path.write_bytes(("".join(json.dumps(x)+"\n" for x in events)).encode())
        seal=json.loads((self.d/"seal.json").read_bytes())
        seal["sha256"]["events.jsonl"]=hashlib.sha256(path.read_bytes()).hexdigest()
        (self.d/"seal.json").write_text(json.dumps(seal))

    def test_direct_excludes_ipc_samples(self):
        self.assertNotIn("shared_write",report(self.d)["ms"])

    def test_wrong_ui_frame(self):
        self.mutate("UI_APPLIED","frame",-1)
        with self.assertRaises(ValueError):report(self.d)

    def test_early_local_buffer_return(self):
        self.mutate("PHYSICAL_RELEASED","ns",0)
        with self.assertRaises(ValueError):report(self.d)

    def test_wrong_model_status(self):
        self.mutate("LOCAL_RESULT","summary","THREE_MODELS_RAN")
        with self.assertRaises(ValueError):report(self.d)
