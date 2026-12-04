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
