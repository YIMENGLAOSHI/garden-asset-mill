import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill.architecture_drafting import centreline,section_hatch,callout,validate_primitives
class DraftingPrimitiveTests(unittest.TestCase):
 def test_centreline_requires_explicit_sources_and_unit(self):
  c=centreline("CL-1",[0,0],[2,0],["axis-A"],"m")
  self.assertEqual(c["line_style"],"CENTER");self.assertEqual(c["status"],"REFERENCE_ONLY")
  with self.assertRaises(ValueError):centreline("CL-2",[0,0],[1,0],[],"m")
 def test_approved_centreline_requires_reviewer(self):
  with self.assertRaises(ValueError):centreline("CL",[0,0],[1,0],["axis"],"m","verified")
  self.assertEqual(centreline("CL",[0,0],[1,0],["axis"],"m","verified","R")["status"],"FORMAL")
 def test_square_hatch_is_clipped_to_region(self):
  h=section_hatch("SEC-1",[[0,0],[2,0],[2,2],[0,2],[0,0]],.5,0,["mesh-face-set-1"],"m")
  self.assertGreater(len(h["segments"]),0)
  for s in h["segments"]:
   self.assertGreaterEqual(min(s["start"][1],s["end"][1]),-1e-9)
   self.assertLessEqual(max(s["start"][1],s["end"][1]),2+1e-9)
 def test_open_and_self_intersecting_regions_rejected(self):
  with self.assertRaises(ValueError):section_hatch("S",[[0,0],[1,0],[1,1]],.1,0,["f"],"m")
  with self.assertRaises(ValueError):section_hatch("S",[[0,0],[2,2],[0,2],[2,0],[0,0]],.1,0,["f"],"m")
 def test_callout_review_state_and_reference_validation(self):
  c=callout("N-1",[1,1],"Check joint",["element-1"])
  self.assertEqual(c["status"],"REFERENCE_ONLY")
  self.assertFalse(validate_primitives([c],{"element-1"})["valid"] is False)
  self.assertFalse(validate_primitives([c],set())["valid"])
if __name__=="__main__":unittest.main()
