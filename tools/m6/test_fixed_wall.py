import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from audit_wall_preflight import audit_fixed_wall


class FixedWallEvidenceTest(unittest.TestCase):
    def replay(self, mutate):
        root=Path(__file__).resolve().parents[2]
        src=next((root/"docs/evidence/m6/wall-restart-20261205-01").glob("preflight-*"))
        events=list(map(json.loads,(src/"events.jsonl").read_bytes().splitlines()))
        samples=list(map(json.loads,(src/"samples.jsonl").read_bytes().splitlines()))
        for row in events+samples:
            row["record_seq"]+=1
        first=min(r["callback_ns"] for r in events if r["kind"]=="proxy")
        events.insert(0,dict(state="CAMERA_TARGET_CONFIGURED",session=events[0]["session"],ns=first-1,
                             expected_rotation=0,target=1,record_seq=1,kind="ledger"))
        mutate(events,first)
        with tempfile.TemporaryDirectory() as name:
            d=Path(name)
            hashes={}
            for file,rows in (("events.jsonl",events),("samples.jsonl",samples)):
                payload=b"".join(json.dumps(r).encode()+b"\n" for r in rows)
                (d/file).write_bytes(payload)
                hashes[file]=hashlib.sha256(payload).hexdigest()
            (d/"seal.json").write_text(json.dumps(dict(records=len(events)+len(samples),sha256=hashes)))
            return audit_fixed_wall(d)

    def test_binding_and_actual_scrfd(self):
        self.assertGreaterEqual(self.replay(lambda rows,first:None)["scrfd_runs"],3)

    def test_reject_late_target_or_missing_run(self):
        with self.assertRaisesRegex(ValueError,"pre-bind"):
            self.replay(lambda rows,first:rows[0].update(ns=first+1))
        with self.assertRaisesRegex(ValueError,"wall model path"):
            self.replay(lambda rows,first:next(r for r in rows if r.get("state")=="REMOTE_STAGES").update(digest="{}"))
