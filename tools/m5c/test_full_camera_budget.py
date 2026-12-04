import re
import unittest

from full_camera_budget import WALL, camera


class CloseRaceTest(unittest.TestCase):
    def test_original(self):
        self.assertEqual(camera((WALL/"events.txt").read_text().splitlines())["releases"],17)

    def test_cancelled_request_needs_physical_proof(self):
        original=(WALL/"events.txt").read_text().splitlines()
        i=next(i for i,s in enumerate(original) if "state=PHYSICAL_RELEASED, request=132," in s)
        proof=next(i for i,s in enumerate(original) if "state=REMOTE_RELEASED, request=132," in s)
        local_close=next(i for i,s in enumerate(original) if "state=LOCAL_CLOSED," in s)
        for name,at,replacement in [
            ("early",i,[re.sub(r", ns=\d+",", ns=1",original[i])]),
            ("old_generation",i,[original[i].replace("generation=1","generation=9")]),
            ("missing",i,[]),("duplicate",i,[original[i],original[i]]),
            ("no_ack",proof,[]),("no_local_close",local_close,[])]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                camera(original[:at]+replacement+original[at+1:])

if __name__=="__main__":
    unittest.main()
