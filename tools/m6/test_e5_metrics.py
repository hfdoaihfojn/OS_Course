import unittest
from e5_metrics import queue_witness

def events(sequence):
    return [dict(ns=i+1,state=s,request=r,queued=q,logical_free=1) for i,(s,r,q) in enumerate(sequence)]

class BackpressureTests(unittest.TestCase):
    def test_drop_new(self):
        rows=events([("QUEUED",1,1),("DROPPED_NEW",2,1),("DISPATCH",1,0)])
        with self.assertRaises(ValueError):queue_witness(rows,1,"old",1,3)
        with self.assertRaises(ValueError):queue_witness(rows,2,"new",1,3)
        full=events([("QUEUED",1,1),("QUEUED",2,2),("DROPPED_NEW",3,2),("DISPATCH",1,1),("CANCELLED_QUEUED",2,0)])
        self.assertEqual(queue_witness(full,2,"new",1,5),{"time_mean":1.5,"max":2})
        full[3]["request"]=3
        with self.assertRaises(ValueError):queue_witness(full,2,"new",1,5)

    def test_drop_old(self):
        rows=events([("QUEUED",1,1),("DROPPED_QUEUED",1,0),("QUEUED",2,1),("DISPATCH",2,0)])
        self.assertEqual(queue_witness(rows,1,"old",1,4)["max"],1)
        rows[1]["request"]=2
        with self.assertRaises(ValueError):queue_witness(rows,1,"old",1,4)
