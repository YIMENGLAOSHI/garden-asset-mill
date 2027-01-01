import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill.architecture_features import analyze_geometric_features,build_feature_records

def box():
 p=[[-1,-2,0],[1,-2,0],[1,2,0],[-1,2,0],[-1,-2,3],[1,-2,3],[1,2,3],[-1,2,3]]
 f=[[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7],[3,2,1],[3,1,0]]
 return {"points":p,"triangles":f}

class FeatureTests(unittest.TestCase):
 def test_deterministic_and_sections(self):
  r=analyze_geometric_features(box(),section_samples=4)
  self.assertEqual(r,analyze_geometric_features(box(),section_samples=4))
  self.assertEqual(len(r["sections"]["samples"]),4)
  self.assertTrue(all(s["status"]=="sampled" for s in r["sections"]["samples"]))
 def test_boundary_edges_reported(self):
  m=box();m["triangles"]=m["triangles"][:-2]
  r=analyze_geometric_features(m)
  self.assertGreater(r["topology_observations"]["boundary_edge_count"],0)
 def test_nonmanifold_edges_reported(self):
  m=box();m["triangles"]=m["triangles"]+[[0,1,2]]
  r=analyze_geometric_features(m)
  self.assertGreater(r["topology_observations"]["nonmanifold_edge_count"],0)
 def test_invalid_mesh_fails_closed(self):
  with self.assertRaises(ValueError):analyze_geometric_features({"points":[[0,0,float("nan")]],"triangles":[]})
 def test_feature_records_are_audited_candidates(self):
  r=analyze_geometric_features(box(),section_samples=3)
  records=build_feature_records(r,"GEO-1")
  self.assertTrue(records)
  self.assertTrue(all(x["status"]=="observed" and x["review_state"]=="pending" for x in records))
  self.assertEqual(len({x["feature_id"] for x in records}),len(records))
if __name__=="__main__":unittest.main()
