import unittest
from summarize_sustained import summarize
class TraceTest(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(frame=i,request=i+30,pid=12,sample_start_ms=2*i,sample_end_ms=2*i+1,
                   pss_kib=280000,main_pss_kib=100000,low_memory=False) for i in range(1,25)]
    def test_constant(self):
        self.assertEqual(summarize(self.rows)["last_minus_second_block_kib"],0)
    def test_reject_invalid_series(self):
        for edit in (dict(frame=1),dict(pid=13),dict(request=31),dict(low_memory=True),dict(sample_end_ms=0)):
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                summarize([*self.rows[:-1],dict(self.rows[-1],**edit)])
    def test_consecutive_stop(self):
        for row in self.rows[-2:]:row["pss_kib"]=365763
        with self.assertRaises(ValueError):summarize(self.rows)


    def test_adb_export_blank_lines(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            trace = Path(folder) / "trace.jsonl"
            trace.write_bytes(b"\r\r\n".join(json.dumps(row).encode() for row in self.rows))
            result = subprocess.check_output([sys.executable, "-B", str(Path(__file__).with_name("summarize_sustained.py")), str(trace)])
            self.assertEqual(json.loads(result)["n"], 24)
