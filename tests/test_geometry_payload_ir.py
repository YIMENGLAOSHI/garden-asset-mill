import copy, os, sys, unittest
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill.geometry_payload_ir import (GeometryPayloadError,build_geometry_payload,
 validate_geometry_payload,verify_geometry_fact_reference,payload_manifest,content_digest)

def cube():
 p=[[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]]
 f=[[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],
    [1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]]
 return p,f

class PayloadTests(unittest.TestCase):
 def setUp(self):
  p,f=cube(); self.r=build_geometry_payload("P1","S1","/Cube",p,f,"m","local:+Z")
 def test_valid(self): self.assertTrue(validate_geometry_payload(self.r))
 def test_digest_stable(self):
  p,f=cube(); self.assertEqual(self.r["content_sha256"],content_digest(p,f))
 def test_tamper(self):
  x=copy.deepcopy(self.r); x["payload"]["points"][0][0]=0.2
  with self.assertRaises(GeometryPayloadError): validate_geometry_payload(x)
 def test_bad_index(self):
  with self.assertRaises(GeometryPayloadError):
   build_geometry_payload("P","S","/",[[0,0,0],[1,0,0],[0,1,0]],[[0,1,3]],"m","local")
 def test_nan(self):
  with self.assertRaises(GeometryPayloadError):
   build_geometry_payload("P","S","/",[[0,0,float("nan")],[1,0,0],[0,1,0]],[[0,1,2]],"m","local")
 def test_bad_transform(self):
  with self.assertRaises(GeometryPayloadError):
   build_geometry_payload("P","S","/",[[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]],"m","local",
    [[1,0,0,0],[0,1,0,0],[0,0,1,0],[1,0,0,1]])
 def test_fact_link(self):
  fact={"geometry_sha256":self.r["content_sha256"],"source_asset_id":"S1",
        "unit":"m","source_node_path":"/Cube"}
  self.assertTrue(verify_geometry_fact_reference(fact,self.r)["passed"])
 def test_fact_mismatch(self):
  fact={"geometry_sha256":"0"*64,"source_asset_id":"S1","unit":"mm","source_node_path":"/x"}
  self.assertFalse(verify_geometry_fact_reference(fact,self.r)["passed"])
 def test_dedup(self):
  x=copy.deepcopy(self.r); x["payload_id"]="P2"
  self.assertEqual(len(payload_manifest([self.r,x])["deduplication_groups"]),1)
 def test_duplicate_id(self):
  with self.assertRaises(GeometryPayloadError): payload_manifest([self.r,self.r])
 def test_unit_not_converted(self):
  r=build_geometry_payload("P","S","/",[[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]],"mm","local")
  self.assertEqual(r["unit"],"mm")
if __name__=="__main__": unittest.main()
