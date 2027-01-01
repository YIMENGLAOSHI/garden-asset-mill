"""GAI-016 cross-domain identity and change-impact audit.

All crosswalk links are explicit inputs. This module never guesses IFC GUIDs,
view membership, geometry identity, or dimension dependencies.
"""
from __future__ import annotations
import hashlib,json

def _digest(value):
 return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")).hexdigest()
def _unique(items,key,label,issues):
 out={}
 for i,item in enumerate(items):
  value=item.get(key)
  if not isinstance(value,str) or not value:
   issues.append({"code":"MISSING_ID","collection":label,"index":i,"field":key})
  elif value in out:
   issues.append({"code":"DUPLICATE_ID","collection":label,"id":value})
  else:out[value]=item
 return out
def _geometry_map(elements,label,issues):
 result={}
 for eid,e in elements.items():
  refs=e.get("geometry_refs")
  if not isinstance(refs,list) or not refs:
   issues.append({"code":"GEOMETRY_REFS_MISSING","collection":label,"element_id":eid});continue
  seen=set();clean=[]
  for ref in refs:
   gid=ref.get("geometry_id");sha=ref.get("sha256")
   if not isinstance(gid,str) or not gid or not isinstance(sha,str) or len(sha)!=64:
    issues.append({"code":"INVALID_GEOMETRY_REFERENCE","collection":label,"element_id":eid});continue
   if gid in seen:issues.append({"code":"DUPLICATE_GEOMETRY_REF","collection":label,"element_id":eid,"geometry_id":gid})
   seen.add(gid);clean.append({"geometry_id":gid,"sha256":sha.lower()})
  result[eid]=sorted(clean,key=lambda x:x["geometry_id"])
 return result
def _geometry_digest(refs):
 return _digest(sorted(refs,key=lambda x:x["geometry_id"]))
def audit_model_bim_drawings(model_snapshot,bim_snapshot,drawing_snapshot,baseline=None):
 issues=[];impacts=[]
 model=_unique(model_snapshot.get("elements",[]),"element_id","model.elements",issues)
 bim=_unique(bim_snapshot.get("elements",[]),"architecture_element_id","bim.elements",issues)
 sheets=_unique(drawing_snapshot.get("sheets",[]),"sheet_id","drawings.sheets",issues)
 model_geo=_geometry_map(model,"model",issues)
 bim_geo=_geometry_map(bim,"bim",issues)
 # The IFC GlobalId is authoritative only as a supplied, explicit mapping.
 guid_to_eid={}
 for eid,b in bim.items():
  guid=b.get("ifc_global_id")
  if not isinstance(guid,str) or not guid:
   issues.append({"code":"IFC_GLOBAL_ID_MISSING","element_id":eid})
  elif guid in guid_to_eid:
   issues.append({"code":"DUPLICATE_IFC_GLOBAL_ID","global_id":guid,"elements":[guid_to_eid[guid],eid]})
  else:guid_to_eid[guid]=eid
 for eid in sorted(model):
  if eid not in bim:
   issues.append({"code":"BIM_ELEMENT_MISSING","element_id":eid});continue
  if eid in model_geo and eid in bim_geo:
   if model_geo[eid]!=bim_geo[eid]:
    issues.append({"code":"BIM_GEOMETRY_STALE","element_id":eid,
                   "model_geometry_digest":_geometry_digest(model_geo[eid]),
                   "bim_geometry_digest":_geometry_digest(bim_geo[eid])})
 for eid in sorted(set(bim)-set(model)):
  issues.append({"code":"ORPHAN_BIM_ELEMENT","element_id":eid})
 referenced=set()
 for sid,sheet in sheets.items():
  for vp in sheet.get("viewports",[]):
   ids=vp.get("source_element_ids",[])
   if not isinstance(ids,list) or not ids:
    issues.append({"code":"VIEWPORT_SOURCE_ELEMENTS_MISSING","sheet_id":sid,"viewport_id":vp.get("viewport_id")})
   for eid in ids:
    referenced.add(eid)
    if eid not in model:
     issues.append({"code":"VIEWPORT_SOURCE_ELEMENT_UNKNOWN","sheet_id":sid,"element_id":eid});continue
    expected=sorted(model_geo.get(eid,[]),key=lambda x:x["geometry_id"])
    supplied=sorted(vp.get("source_geometry_refs",[]),key=lambda x:x.get("geometry_id",""))
    if expected!=supplied:
     issues.append({"code":"DRAWING_VIEW_GEOMETRY_STALE","sheet_id":sid,"viewport_id":vp.get("viewport_id"),"element_id":eid})
  for dim in sheet.get("dimensions",[]):
   eid=dim.get("source_element_id")
   if eid not in model:
    issues.append({"code":"DIMENSION_SOURCE_ELEMENT_UNKNOWN","sheet_id":sid,"dimension_id":dim.get("dimension_id")});continue
   if dim.get("approval") in ("human_confirmed","verified"):
    current=_geometry_digest(model_geo.get(eid,[]))
    if dim.get("source_geometry_digest")!=current:
     issues.append({"code":"APPROVED_DIMENSION_SOURCE_STALE","sheet_id":sid,"dimension_id":dim.get("dimension_id"),"element_id":eid})
   elif dim.get("approval") not in ("pending","rejected"):
    issues.append({"code":"INVALID_DIMENSION_APPROVAL","sheet_id":sid,"dimension_id":dim.get("dimension_id")})
 # Baseline comparison makes the change-impact report actionable and deterministic.
 changed=[]
 if baseline is not None:
  bmodel=_unique(baseline.get("model",{}).get("elements",[]),"element_id","baseline.model",issues)
  bgeo=_geometry_map(bmodel,"baseline.model",issues)
  for eid in sorted(set(model)|set(bmodel)):
   if eid not in bmodel:
    changed.append({"element_id":eid,"change":"ADDED"})
   elif eid not in model:
    changed.append({"element_id":eid,"change":"REMOVED"})
   elif bgeo.get(eid)!=model_geo.get(eid):
    changed.append({"element_id":eid,"change":"GEOMETRY_CHANGED",
                    "previous_digest":_geometry_digest(bgeo.get(eid,[])),
                    "current_digest":_geometry_digest(model_geo.get(eid,[]))})
  for change in changed:
   eid=change["element_id"]
   affected=[sid for sid,s in sheets.items() if any(eid in vp.get("source_element_ids",[]) for vp in s.get("viewports",[]))]
   change["affected_sheets"]=sorted(affected)
   change["requires_dimension_review"]=any(d.get("source_element_id")==eid for s in sheets.values() for d in s.get("dimensions",[]))
   impacts.append(change)
 # Missing mappings and stale dependencies block a claim of consistency.
 stale_codes={"BIM_GEOMETRY_STALE","DRAWING_VIEW_GEOMETRY_STALE","APPROVED_DIMENSION_SOURCE_STALE"}
 status="BLOCKED" if issues else ("CHANGE_IMPACT_REVIEW_REQUIRED" if changed else "CONSISTENT")
 return {"schema":"GAI-CrossDomainAudit-0.1","status":status,
         "model_element_count":len(model),"bim_element_count":len(bim),"sheet_count":len(sheets),
         "issues":issues,"changed_elements":changed,"change_impacts":impacts,
         "summary":{"issue_count":len(issues),"stale_dependency_count":sum(x["code"] in stale_codes for x in issues),
                    "changed_element_count":len(changed)},
         "limitations":["Only explicit supplied identity and dependency links are audited; no fuzzy name or geometric matching is attempted.",
                        "IFC GlobalIds are checked for presence and uniqueness, not independently read from an IFC file by this module.",
                        "A passing identity/hash audit does not establish structural adequacy, code compliance, dimension correctness or fabrication approval."]}
