import unittest
from window_metrics import measure, distribution
from cpu_sample import percent

class MetricsTest(unittest.TestCase):
    def test_rank(self):
        self.assertEqual(distribution(range(1,21)),dict(n=20,mean=10.5,p50=10,p95=19))
        self.assertIsNone(distribution([])["p95"])

    def test_window_and_cancellation(self):
        def row(r,s,t):return dict(request=r,session="s",kind="ledger",state=s,ns=t)
        ev=[row(1,"QUEUED",7),row(1,"DISPATCH",10),row(1,"CAMERA_OFFER",9),row(1,"CAMERA_RESULT",19),
            row(2,"QUEUED",13),row(2,"CANCELLED_QUEUED",20)]
        v=measure(ev,10,20)
        self.assertEqual(v["stage_ms"]["queue"]["mean"],3e-6)
        self.assertEqual(v["window_counts"].get("CANCELLED_QUEUED",0),0)
        self.assertEqual(v["whole_trial_counts"]["CANCELLED_QUEUED"],1)
        with self.assertRaises(ValueError):measure(ev[1:],10,20)
        with self.assertRaises(ValueError):measure(ev+[ev[0]],10,20)

    def test_cpu(self):
        a=dict(pid=3,start_ticks=1,cpu_ticks=100,clock_hz=100,host_mid_ns=0)
        b=dict(a,cpu_ticks=250,host_mid_ns=10**9)
        self.assertEqual(percent(a,b),150)
        with self.assertRaises(ValueError):percent(a,dict(b,start_ticks=3))

if __name__=="__main__":unittest.main()
