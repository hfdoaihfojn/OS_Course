import json
import tempfile
import unittest
import uuid
from pathlib import Path

from calibration_revision import SUPPLEMENT, compare_revision
from calibrate_sequences import ROOT, encoded, sha
from test_calibrate_sequences import fixture


class SupplementTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.bundle, self.plan, self.parent = fixture(self.base)
        folder = ROOT / 'docs/evidence/m4/supplement-registration-20261118'
        self.registration = json.loads((folder/'registration.json').read_bytes())
        self.revision = json.loads((folder/'analysis-revision.json').read_bytes())
        parent = json.loads(self.parent)
        ids = self.revision['original_ids'] + [self.revision['original_gap']]
        for slot, entry, key in zip(parent['slots'], self.bundle['entries'], ids):
            slot['id'] = entry['id'] = key
        self.parent = encoded(parent)
        old = self.bundle['entries'][:-1]
        self.inventory = encoded({e['id']: {k:e[k] for k in ('capture_sha256','mapping_sha256')} for e in old})
        self.new = self.bundle['entries'][-1]
        self.new['id'] = SUPPLEMENT
        session = str(uuid.uuid4())
        for kind,extra in [('capture',{'session':session}),('mapping',{}),('truth',{})]:
            self.change(kind,dict(camera_session=session,**extra))
        slot = parent['slots'][-1]
        self.registration.update(status='approved-frozen', approval_reference='synthetic-test-only',
                                 synthetic_only=True, parent_sha256=sha(self.parent), collection_date=slot['date'],
                                 device=slot['device'])
        self.revision.update(status='approved-frozen', approval_reference='synthetic-test-only',
                             synthetic_only=True, parent_sha256=sha(self.parent), slot_bindings_sha256=sha(self.inventory))
        self.bundle['supplement_apk_sha256'] = self.registration['apk_sha256']
        self.bind()

    def change(self, kind, values):
        path = self.base/self.new[kind]
        data = json.loads(path.read_bytes())
        data.update(values)
        path.write_bytes(encoded(data))
        self.new[kind+'_sha256'] = sha(path.read_bytes())

    def bind(self):
        self.revision['registration_sha256'] = sha(encoded(self.registration))
        self.bundle['revision_sha256'] = sha(encoded(self.revision))
        self.bundle_pin = sha(encoded(self.bundle))

    def run_comparison(self):
        return compare_revision(self.base,encoded(self.bundle),self.bundle_pin,encoded(self.revision),
                                sha(encoded(self.revision)),self.parent,encoded(self.registration),
                                self.inventory,self.plan,synthetic=True)

    def test_54_synthetic_candidates_keep_new_id(self):
        result = self.run_comparison()
        self.assertEqual(54,len(result['ranked']))
        self.assertEqual((29,30,1),(result['original_saved'],result['original_planned'],result['supplement_saved']))
        for report in result['candidate_frame_counts']:
            ids = [p['slot'] for p in report['presentation_metrics']]
            self.assertEqual(set(ids),set(self.revision['original_ids'])|{SUPPLEMENT})
            self.assertEqual(len(ids),30)
        self.assertFalse(result['production_approved'])

    def test_ids_and_counts(self):
        entries = self.bundle['entries']
        for items in [entries[:-1],entries+[self.new],entries[:-1]+[entries[0]],
                      entries[:-1]+[dict(self.new,id=self.revision['original_gap'])]]:
            with self.subTest(count=len(items)):
                self.bundle['entries']=items
                self.bind()
                with self.assertRaisesRegex(ValueError,'bundle IDs'): self.run_comparison()

    def test_preapproval_blocked(self):
        self.revision['status']='prepared-awaiting-approval'
        self.bind()
        with self.assertRaisesRegex(ValueError,'approval'): self.run_comparison()

    def test_postfreeze_bundle_tamper(self):
        self.new['capture_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'external pin'): self.run_comparison()

    def test_original_content_swap_with_new_bundle_digest(self):
        a,b=self.bundle['entries'][:2]
        a['capture_sha256']=b['capture_sha256']
        self.bind()
        with self.assertRaisesRegex(ValueError,'original bytes'): self.run_comparison()

    def test_inventory_or_registration_sha(self):
        for name in ('inventory','parent'):
            old=getattr(self,name)
            setattr(self,name,old+b' ')
            with self.assertRaisesRegex(ValueError,'source digest'):self.run_comparison()
            setattr(self,name,old)
        self.registration['collection_date']='2030-01-01'
        with self.assertRaisesRegex(ValueError,'source digest'):self.run_comparison()

    def test_new_session_attempt_and_file(self):
        first=json.loads((self.base/self.bundle['entries'][0]['capture']).read_bytes())
        orig=json.loads((self.base/self.new['capture']).read_bytes())
        for key in ['session','file_id','attempt']:
            self.change('capture',{key:first[key]})
            self.bind()
            with self.assertRaises(ValueError):self.run_comparison()
            self.change('capture',orig)

    def test_raw_sha(self):
        with (self.base/self.new['mapping']).open('ab') as f:f.write(b' ')
        with self.assertRaisesRegex(ValueError,'digest mismatch'):self.run_comparison()
