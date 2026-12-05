"""Exercise the public verifier on modified temporary copies of a sealed E5 trial."""
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from e5_metrics import report

class DropNewEvidenceTests(unittest.TestCase):
    def setUp(self):
        batch=Path(__file__).resolve().parents[2]/"docs/evidence/m6/e5-k90-v1"
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        for f in ("freeze.json","reference.json"):shutil.copyfile(batch/f,root/f)
        self.trial=root/"run-02"
        self.trial.mkdir()
        for f in ("condition.json","seal.json","events.jsonl","samples.jsonl"):
            shutil.copyfile(batch/"run-02"/f,self.trial/f)

    def change(self,state,field,value):
        path=self.trial/"events.jsonl"
        events=[json.loads(line) for line in path.read_bytes().splitlines()]
        next(e for e in events if e.get("state")==state)[field]=value
        path.write_bytes("".join(json.dumps(e)+"\n" for e in events).encode())
        seal=json.loads((self.trial/"seal.json").read_bytes())
        seal["sha256"][path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
        (self.trial/"seal.json").write_text(json.dumps(seal))

    def test_claimed_policy(self):
        self.change("QUEUE_CONFIG","drop_new",False)
        with self.assertRaises(ValueError):report(self.trial)

    def test_refused_input_cannot_be_queued(self):
        self.change("DROPPED_NEW","state","QUEUED")
        with self.assertRaises(ValueError):report(self.trial)

    def test_false_physical_proof(self):
        self.change("REMOTE_RELEASED","generation",99)
        with self.assertRaises(ValueError):report(self.trial)
