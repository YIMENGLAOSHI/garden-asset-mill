import os,sys,unittest,copy
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill.architecture_dimensions import make_dimension,validate_dimensions,dimension_schedule
M={"points":[[0,0,0],[3,4,0],[3,4,12]],"triangles":[[0,1,2]]}
class DimensionProvenanceTests(unittest.TestCase):
 def test_pending_measurement_is_not_formal(self):
  d=make_dimension(M,"D-1",0,1,"m")
  self.assertEqual(d["value"],5.0);self.assertFalse(d["renderable_as_formal_dimension"])
  self.assertEqual(validate_dimensions(M,[d])["reference_only_dimensions"],["D-1"])
 def test_confirmed_dimension_requires_reviewer(self):
  with self.assertRaises(ValueError):make_dimension(M,"D-1",0,1,"m",approval="human_confirmed")
  d=make_dimension(M,"D-1",0,1,"m",approval="human_confirmed",reviewer="reviewer-1")
  self.assertTrue(d["renderable_as_formal_dimension"])
 def test_axis_measurement(self):
  d=make_dimension(M,"D-z",0,2,"mm",measurement="z")
  self.assertEqual(d["value"],12.0)
 def test_digest_change_blocks(self):
  d=make_dimension(M,"D-1",0,1,"m")
  changed=copy.deepcopy(M);changed["points"][1]=[4,4,0]
  self.assertIn("SOURCE_MESH_DIGEST_MISMATCH",[x["code"] for x in validate_dimensions(changed,[d])["issues"]])
 def test_tampered_endpoint_is_blocked(self):
  d=make_dimension(M,"D-1",0,1,"m");d["source"]["endpoint_coordinates"][0]=[99,99,99]
  self.assertIn("SOURCE_COORDINATE_MISMATCH",[x["code"] for x in validate_dimensions(M,[d])["issues"]])
 def test_schedule_status(self):
  d=make_dimension(M,"D-1",0,1,"m")
  self.assertEqual(dimension_schedule(M,[d])["status"],"REFERENCE_ONLY")
if __name__=="__main__":unittest.main()
