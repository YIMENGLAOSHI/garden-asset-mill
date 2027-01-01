import os,sys,unittest,json,hashlib
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill.architecture_sheets import make_sheet,validate_drawing_set,build_drawing_set
CONV={"version":"v0.2","numbering":{"grammar":"<project>-<level><category>-<sequence>"}}
def sheet(sid="GP-00",number="EDC-00OT-01",basis="declared"):
 return make_sheet(sid,"General notes","EDC","A","2027-01-01",50,"mm",420,297,[{"viewport_id":"V1","view_name":"Front elevation","asset_ref":"front.svg","x_mm":20,"y_mm":20,"width_mm":180,"height_mm":150,"source_geometry_id":"GEO-1"}],{"drawing_number":number,"drawing_name":"General notes","format":"A3","author":"design-team","basis":"declared" if basis=="declared" else "inferred: Z-band cluster"},grade="REFERENCE",basis=basis)
class SheetCompositionTests(unittest.TestCase):
 def test_sheet_ir(self):
  self.assertEqual(sheet()["page"]["orientation"],"landscape")
 def test_viewport_outside_page_rejected(self):
  with self.assertRaises(ValueError): make_sheet("S","T","P","A","D",50,"mm",100,100,[{"viewport_id":"V","view_name":"v","asset_ref":"a.svg","x_mm":90,"y_mm":0,"width_mm":20,"height_mm":20,"source_geometry_id":"G"}],{"drawing_number":"N","drawing_name":"n","format":"A4","author":"a","basis":"declared"})
 def test_duplicate_drawing_number_blocked(self):
  self.assertFalse(validate_drawing_set([sheet(),sheet("GP-01")],CONV)["valid"])
 def test_inferred_basis_labelled(self):
  s=sheet(basis="inferred");self.assertTrue(validate_drawing_set([s],CONV)["valid"])
  s["title_block"]["basis"]="source level";self.assertFalse(validate_drawing_set([s],CONV)["valid"])
 def test_exports_index_and_hashes(self):
  files,manifest=build_drawing_set([sheet()],CONV)
  self.assertIn("GP-00.svg",files);self.assertIn("drawing-set-index.json",files)
  self.assertEqual(manifest["files"]["GP-00.svg"],hashlib.sha256(files["GP-00.svg"].encode()).hexdigest())
  self.assertEqual(json.loads(files["drawing-set-index.json"])["sheets"][0]["drawing_number"],"EDC-00OT-01")
 def test_unsafe_asset_reference_rejected(self):
  with self.assertRaises(ValueError): make_sheet("S","T","P","A","D",50,"mm",100,100,[{"viewport_id":"V","view_name":"v","asset_ref":"../secret.svg","x_mm":1,"y_mm":1,"width_mm":20,"height_mm":20,"source_geometry_id":"G"}],{"drawing_number":"N","drawing_name":"n","format":"A4","author":"a","basis":"declared"})
if __name__=="__main__":unittest.main()
