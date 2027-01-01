import os,sys,unittest,copy
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill.architecture_consistency import audit_model_bim_drawings,_geometry_digest
H1="a"*64;H2="b"*64
def fixture():
 refs=[{"geometry_id":"G-1","sha256":H1}]
 model={"elements":[{"element_id":"E-1","geometry_refs":refs}]}
 bim={"elements":[{"architecture_element_id":"E-1","ifc_global_id":"0f"*16,"geometry_refs":refs}]}
 drawings={"sheets":[{"sheet_id":"S-1","viewports":[{"viewport_id":"V-1","source_element_ids":["E-1"],"source_geometry_refs":refs}],"dimensions":[{"dimension_id":"D-1","source_element_id":"E-1","source_geometry_digest":_geometry_digest(refs),"approval":"human_confirmed"}]}]}
 return model,bim,drawings
class CrossDomainAuditTests(unittest.TestCase):
 def test_consistent_identity_and_hashes_pass(self):
  m,b,d=fixture();r=audit_model_bim_drawings(m,b,d)
  self.assertEqual(r["status"],"CONSISTENT");self.assertEqual(r["issues"],[])
 def test_missing_bim_mapping_blocks(self):
  m,b,d=fixture();b["elements"]=[]
  self.assertIn("BIM_ELEMENT_MISSING",[x["code"] for x in audit_model_bim_drawings(m,b,d)["issues"]])
 def test_bim_geometry_drift_blocks(self):
  m,b,d=fixture();b["elements"][0]["geometry_refs"]=[{"geometry_id":"G-1","sha256":H2}]
  self.assertIn("BIM_GEOMETRY_STALE",[x["code"] for x in audit_model_bim_drawings(m,b,d)["issues"]])
 def test_stale_drawing_and_approved_dimension_block(self):
  m,b,d=fixture();m["elements"][0]["geometry_refs"]=[{"geometry_id":"G-1","sha256":H2}]
  codes=[x["code"] for x in audit_model_bim_drawings(m,b,d)["issues"]]
  self.assertIn("DRAWING_VIEW_GEOMETRY_STALE",codes);self.assertIn("APPROVED_DIMENSION_SOURCE_STALE",codes)
 def test_duplicate_ifc_global_id_blocks(self):
  m,b,d=fixture();b["elements"].append({"architecture_element_id":"E-2","ifc_global_id":"0f"*16,"geometry_refs":[{"geometry_id":"G-2","sha256":H1}]})
  self.assertIn("DUPLICATE_IFC_GLOBAL_ID",[x["code"] for x in audit_model_bim_drawings(m,b,d)["issues"]])
 def test_baseline_change_impact_lists_affected_sheets(self):
  m,b,d=fixture();base={"model":copy.deepcopy(m)}
  m["elements"][0]["geometry_refs"]=[{"geometry_id":"G-1","sha256":H2}]
  r=audit_model_bim_drawings(m,b,d,base)
  self.assertEqual(r["status"],"BLOCKED")
  self.assertEqual(r["change_impacts"][0]["affected_sheets"],["S-1"])
  self.assertTrue(r["change_impacts"][0]["requires_dimension_review"])
 def test_unreviewed_dimension_does_not_claim_formal_staleness(self):
  m,b,d=fixture();d["sheets"][0]["dimensions"][0]["approval"]="pending"
  d["sheets"][0]["dimensions"][0]["source_geometry_digest"]="old"
  m["elements"][0]["geometry_refs"]=[{"geometry_id":"G-1","sha256":H2}]
  codes=[x["code"] for x in audit_model_bim_drawings(m,b,d)["issues"]]
  self.assertNotIn("APPROVED_DIMENSION_SOURCE_STALE",codes)
if __name__=="__main__":unittest.main()
