"""GAI-013 dimension provenance and approval gate.

Dimensions are measurements of explicitly selected source vertices. They are not
design intent or fabrication dimensions unless separately human-confirmed.
"""
from __future__ import annotations
import hashlib,json,math

APPROVED={"human_confirmed","verified"}
def mesh_digest(mesh):
 raw=json.dumps(mesh,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
 return hashlib.sha256(raw).hexdigest()

def _points(mesh):
 pts=mesh.get("points")
 if not isinstance(pts,list) or not pts:raise ValueError("mesh points required")
 out=[]
 for p in pts:
  if not isinstance(p,(list,tuple)) or len(p)!=3 or any(not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) for v in p):
   raise ValueError("invalid mesh vertex")
  out.append(tuple(float(v) for v in p))
 return out

def make_dimension(mesh, dimension_id, vertex_a, vertex_b, unit,
                   measurement="euclidean", approval="pending", reviewer=None,
                   note=None):
 pts=_points(mesh)
 if not isinstance(dimension_id,str) or not dimension_id.strip():raise ValueError("dimension_id required")
 for i in (vertex_a,vertex_b):
  if not isinstance(i,int) or isinstance(i,bool) or i<0 or i>=len(pts):raise ValueError("vertex index out of range")
 if vertex_a==vertex_b:raise ValueError("dimension endpoints must differ")
 if unit not in ("m","mm","cm","ft","in"):raise ValueError("explicit supported unit required")
 if measurement not in ("euclidean","x","y","z"):raise ValueError("unsupported measurement")
 if approval not in ("pending","human_confirmed","verified","rejected"):raise ValueError("invalid approval")
 if approval in APPROVED and (not isinstance(reviewer,str) or not reviewer.strip()):
  raise ValueError("approved dimensions require reviewer identity")
 a,b=pts[vertex_a],pts[vertex_b]
 if measurement=="euclidean":value=math.dist(a,b)
 else:value=abs(b[{"x":0,"y":1,"z":2}[measurement]]-a[{"x":0,"y":1,"z":2}[measurement]])
 if value<=1e-12:raise ValueError("dimension length must be positive")
 return {"dimension_id":dimension_id,"kind":"linear","measurement":measurement,
         "value":value,"unit":unit,"source":{"mesh_sha256":mesh_digest(mesh),
         "vertex_indices":[vertex_a,vertex_b],"endpoint_coordinates":[list(a),list(b)]},
         "approval":approval,"reviewer":reviewer,"note":note,
         "renderable_as_formal_dimension":approval in APPROVED,
         "warning":None if approval in APPROVED else "REFERENCE_MEASUREMENT_NOT_APPROVED_FOR_CONSTRUCTION"}

def validate_dimensions(mesh, dimensions):
 digest=mesh_digest(mesh); pts=_points(mesh); issues=[]; seen=set()
 for i,d in enumerate(dimensions):
  did=d.get("dimension_id")
  if not isinstance(did,str) or not did or did in seen:issues.append({"index":i,"code":"DUPLICATE_OR_MISSING_DIMENSION_ID"})
  seen.add(did)
  src=d.get("source",{})
  if src.get("mesh_sha256")!=digest:issues.append({"index":i,"code":"SOURCE_MESH_DIGEST_MISMATCH"})
  ids=src.get("vertex_indices",[])
  if len(ids)!=2 or any(not isinstance(x,int) or isinstance(x,bool) or x<0 or x>=len(pts) for x in ids):
   issues.append({"index":i,"code":"INVALID_SOURCE_VERTEX_REFERENCE"});continue
  if src.get("endpoint_coordinates")!=[list(pts[ids[0]]),list(pts[ids[1]])]:
   issues.append({"index":i,"code":"SOURCE_COORDINATE_MISMATCH"})
  if d.get("approval") in APPROVED and not d.get("reviewer"):
   issues.append({"index":i,"code":"APPROVAL_WITHOUT_REVIEWER"})
  if d.get("renderable_as_formal_dimension") != (d.get("approval") in APPROVED):
   issues.append({"index":i,"code":"RENDERABILITY_APPROVAL_MISMATCH"})
 return {"valid":not issues,"issues":issues,"source_mesh_sha256":digest,
         "formal_dimensions":[d["dimension_id"] for d in dimensions if d.get("approval") in APPROVED and d.get("renderable_as_formal_dimension")],
         "reference_only_dimensions":[d["dimension_id"] for d in dimensions if d.get("approval") not in APPROVED]}

def dimension_schedule(mesh, dimensions):
 audit=validate_dimensions(mesh,dimensions)
 return {"schema":"GAI-DimensionSchedule-0.1","source_mesh_sha256":audit["source_mesh_sha256"],
         "validation":audit,"dimensions":dimensions,
         "status":"BLOCKED" if not audit["valid"] else ("REVIEWED_DIMENSIONS_PRESENT" if audit["formal_dimensions"] else "REFERENCE_ONLY")}
