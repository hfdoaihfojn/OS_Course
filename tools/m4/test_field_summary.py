import unittest
import test_heldout_protocol as parent
from field_summary import coverage


class FieldCoverageTest(unittest.TestCase):
    def test_complete_and_truncated_window(self):
        rules={"window_ms":15000,"max_gap_ms":1500}
        def rows(times):
            return [dict(time_ms=t,epoch=1,frame_id=i) for i,t in enumerate(times)]
        self.assertEqual(coverage(rows(range(0,15000,1000)),15004,rules),"complete")
        self.assertEqual(coverage(rows([100]),15004,rules),"truncated")
        self.assertEqual(coverage(rows([100,15100]),15105,rules),"invalid_time_or_over_window")
        self.assertEqual(coverage(rows([100,100]),15000,rules),"invalid_time_or_duplicate")

    def test_original_per_row_guard_rejects_versionless_no_face(self):
        fixture=parent.HeldoutFreezeTest()
        fixture.setUp()
        entry=fixture.record(0,[.9]*4)
        def placeholder(data):
            data["rows"][0].update(template_version=-1,outcome="NO_FACE",candidates=0,
                                   pad=None,cosine=None,gap=None,top_candidate=None)
        fixture.mutate(entry,"capture",placeholder)
        with self.assertRaisesRegex(ValueError,"template contract"):
            fixture.run_report()
