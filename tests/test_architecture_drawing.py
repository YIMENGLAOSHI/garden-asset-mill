import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill.architecture_drawing import project_mesh,section_segments,build_drawing_bundle

def cube():
 p=[[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]]
 f=[[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7],[3,2,1],[3,1,0]]
 return {"points":p,"triangles":f}

class DrawingProjectionTests(unittest.TestCase):
 def test_three_orthographic_views(self):
  m=cube()
  for v in ("front","side","plan"):
   r=project_mesh(m,v)
   self.assertGreater(len(r["edges"]),0)
   self.assertEqual(r["source_mesh_sha256"],project_mesh(m,v)["source_mesh_sha256"])
 def test_midplane_section(self):
  r=section_segments(cube(),axis=2,offset=.5)
  self.assertGreater(len(r["segments"]),0)
 def test_exports_have_manifest_and_matching_hashes(self):
  files,manifest=build_drawing_bundle(cube(),"GEO-1","m")
  self.assertIn("front.svg",files);self.assertIn("front.dxf",files)
  self.assertEqual(manifest["files"]["front.svg"],__import__("hashlib").sha256(files["front.svg"].encode()).hexdigest())
  self.assertEqual(manifest["drawing_status"],"GEOMETRY_DERIVED_NOT_CONSTRUCTION_APPROVED")
 def test_unit_required(self):
  with self.assertRaises(ValueError):build_drawing_bundle(cube(),"GEO-1","unknown")
 def test_invalid_index_rejected(self):
  m=cube();m["triangles"][0]=[0,1,99]
  with self.assertRaises(ValueError):project_mesh(m,"front")
if __name__=="__main__":unittest.main()
