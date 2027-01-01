import copy, os, sys, unittest
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill.architecture_ir import example_document
from mill.architecture_ir_v02 import upgrade_v01_to_v02, validate_payload_references, ArchitectureIRV02Error

class ArchitectureIRV02Tests(unittest.TestCase):
 def setUp(self):
  self.doc=upgrade_v01_to_v02(example_document())
  self.payload={"payload_id":"P1","content_sha256":"b"*64}
  self.doc["geometry_facts"][0]["geometry_payload_refs"]=[{"payload_id":"P1","content_sha256":"b"*64}]
 def test_lossless_version_upgrade(self):
  old=example_document(); new=upgrade_v01_to_v02(old)
  self.assertEqual(new["schema_version"],"0.2.0")
  self.assertEqual(new["elements"],old["elements"])
  self.assertEqual(new["geometry_facts"][0]["geometry_payload_refs"],[])
  self.assertEqual(old["schema_version"],"0.1.0")
 def test_valid_ref(self):
  self.assertTrue(validate_payload_references(self.doc,[self.payload])["passed"])
 def test_missing_payload(self):
  self.assertFalse(validate_payload_references(self.doc,[])["passed"])
 def test_digest_mismatch(self):
  bad=copy.deepcopy(self.payload); bad["content_sha256"]="c"*64
  self.assertFalse(validate_payload_references(self.doc,[bad])["passed"])
 def test_duplicate_payload_id(self):
  with self.assertRaises(ArchitectureIRV02Error):
   validate_payload_references(self.doc,[self.payload,self.payload])
 def test_duplicate_ref(self):
  self.doc["geometry_facts"][0]["geometry_payload_refs"].append({"payload_id":"P1","content_sha256":"b"*64})
  self.assertFalse(validate_payload_references(self.doc,[self.payload])["passed"])
 def test_wrong_version_rejected(self):
  with self.assertRaises(ArchitectureIRV02Error):
   upgrade_v01_to_v02(self.doc)
if __name__=="__main__": unittest.main()
