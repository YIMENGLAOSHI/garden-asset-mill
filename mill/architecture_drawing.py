# -*- coding: utf-8 -*-
"""GAI-012 deterministic orthographic projection and drawing exports.

Outputs mesh-derived projection linework, not a construction-ready architectural drawing.
Coordinates retain source units; no hidden-line removal or semantic dimension inference.
"""
from __future__ import annotations
import hashlib, json, math
from collections import defaultdict

RULESET={"id":"GAI-012-orthographic-projection","version":"0.1.0"}
VIEWS={
 "front":{"axes":(0,2),"name":"Front elevation (X-Z)"},
 "side":{"axes":(1,2),"name":"Side elevation (Y-Z)"},
 "plan":{"axes":(0,1),"name":"Plan (X-Y)"},
}
def _hash(x):
 return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def _file_hash(content):\n return hashlib.sha256(content.encode("utf-8")).hexdigest()\n\ndef _cross(a,b):
 return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def _sub(a,b):return tuple(a[i]-b[i] for i in range(3))
def _dot(a,b):return sum(a[i]*b[i] for i in range(3))
def _norm(a):return math.sqrt(_dot(a,a))
def _unit(a):
 n=_norm(a)
 return tuple(x/n for x in a) if n>1e-15 else (0.,0.,0.)

def _validate(mesh):
 p=mesh.get("points"); f=mesh.get("triangles")
 if not isinstance(p,list) or not p or not isinstance(f,list) or not f:raise ValueError("non-empty triangle mesh required")
 for q in p:
  if not isinstance(q,(list,tuple)) or len(q)!=3 or not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in q):raise ValueError("invalid vertex")
 for i,t in enumerate(f):
  if not isinstance(t,(list,tuple)) or len(t)!=3 or any(not isinstance(k,int) or isinstance(k,bool) or k<0 or k>=len(p) for k in t) or len(set(t))<3:raise ValueError("invalid triangle %d"%i)
 return [tuple(map(float,q)) for q in p], [tuple(t) for t in f]

def project_mesh(mesh, view="front", include_feature_edges=False):
 if view not in VIEWS:raise ValueError("view must be front, side or plan")
 pts,faces=_validate(mesh); axes=VIEWS[view]["axes"]
 edge_faces=defaultdict(list); normals=[]
 for fi,f in enumerate(faces):
  a,b,c=(pts[i] for i in f); n=_unit(_cross(_sub(b,a),_sub(c,a))); normals.append(n)
  for x,y in ((f[0],f[1]),(f[1],f[2]),(f[2],f[0])):edge_faces[tuple(sorted((x,y)))].append(fi)
 # View direction is the omitted positive axis. Silhouette edges occur at boundaries
 # or where incident faces switch front/back orientation.
 view_axis=({0,1,2}-{axes}).pop()
 edges=[]
 for (a,b),inc in sorted(edge_faces.items()):
  vals=[normals[i][view_axis] for i in inc]
  silhouette=(len(inc)==1 or (min(vals)<=1e-10 and max(vals)>=-1e-10) or min(vals)<0<max(vals))
  if silhouette or include_feature_edges:
   pa=(pts[a][axes[0]],pts[a][axes[1]])
   pb=(pts[b][axes[0]],pts[b][axes[1]])
   if math.dist(pa,pb)>1e-12:
    edges.append({"vertices":[a,b],"points":[list(pa),list(pb)],"kind":"silhouette" if silhouette else "mesh_edge","source_faces":inc})
 coords=[(p[axes[0]],p[axes[1]]) for p in pts]
 return {"view":view,"view_name":VIEWS[view]["name"],"axes":list(axes),
         "bounds":{"min":[min(x[k] for x in coords) for k in (0,1)],
                   "max":[max(x[k] for x in coords) for k in (0,1)]},
         "edges":edges,"source_mesh_sha256":_hash(mesh),
         "limitations":["Orthographic projection of mesh silhouette edges; hidden-line removal is not performed.",
                        "No architectural semantics, opening recognition, material, load path or construction intent is inferred.",
                        "Dimensions are coordinate extents in source units, not verified fabrication dimensions."]}

def section_segments(mesh, axis=2, offset=0.0, tolerance=1e-9):
 if axis not in (0,1,2) or not isinstance(offset,(int,float)) or not math.isfinite(offset) or tolerance<=0:raise ValueError("invalid section plane")
 pts,faces=_validate(mesh); uv=[i for i in range(3) if i!=axis]; segs=[]
 for fi,f in enumerate(faces):
  hits=[]
  tri=[pts[i] for i in f]
  for k in range(3):
   a,b=tri[k],tri[(k+1)%3]; da=a[axis]-offset; db=b[axis]-offset
   if abs(da)<=tolerance:hits.append(a)
   if (da < -tolerance and db > tolerance) or (da > tolerance and db < -tolerance):
    t=da/(da-db);hits.append(tuple(a[j]+t*(b[j]-a[j]) for j in range(3)))
  unique=[]
  for p in hits:
   if not any(_norm(_sub(p,q))<=tolerance for q in unique):unique.append(p)
  if len(unique)>=2:
   # For a coplanar triangle, only its perimeter is not a unique section.
   if len(unique)>2: continue
   segs.append({"source_face":fi,"points":[[unique[0][uv[0]],unique[0][uv[1]]],[unique[1][uv[0]],unique[1][uv[1]]]]})
 return {"plane":{"axis":axis,"offset":float(offset),"tolerance":float(tolerance)},
         "axes":uv,"segments":segs,"source_mesh_sha256":_hash(mesh),
         "warning":"Segments are not stitched into closed loops; coplanar-face cases are omitted."}

def _svg_linework(projection,title,unit):
 b=projection["bounds"]; w=max(b["max"][0]-b["min"][0],1e-9); h=max(b["max"][1]-b["min"][1],1e-9)
 pad=max(w,h)*0.06; W=w+2*pad; H=h+2*pad
 def xy(p):return (p[0]-b["min"][0]+pad, H-(p[1]-b["min"][1]+pad))
 lines=[]
 for e in projection["edges"]:
  a=xy(e["points"][0]);c=xy(e["points"][1])
  lines.append('<line x1="%.9g" y1="%.9g" x2="%.9g" y2="%.9g" stroke="black" stroke-width="%.9g"/>'%(a[0],a[1],c[0],c[1],max(W,H)*0.001))
 lines.append('<text x="%.9g" y="%.9g" font-size="%.9g">%s | unit: %s</text>'%(pad,H-pad/3,max(W,H)*0.025,title,unit))
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %.9g %.9g">\n%s\n</svg>\n'%(W,H,"\n".join(lines))

def _dxf(projection,unit):
 out=["0","SECTION","2","HEADER","9","$INSUNITS","70",str({"in":1,"ft":2,"mm":4,"cm":5,"m":6}.get(unit,0)),"0","ENDSEC","0","SECTION","2","ENTITIES"]
 for e in projection["edges"]:
  a,c=e["points"]
  out += ["0","LINE","8","SILHOUETTE" if e["kind"]=="silhouette" else "MESH_EDGE",
          "10","%.12g"%a[0],"20","%.12g"%a[1],"30","0",
          "11","%.12g"%c[0],"21","%.12g"%c[1],"31","0"]
 out += ["0","ENDSEC","0","EOF"]
 return "\n".join(out)+"\n"

def build_drawing_bundle(mesh, geometry_id, unit):
 if unit not in ("m","mm","cm","ft","in"):raise ValueError("explicit supported unit required")
 views={k:project_mesh(mesh,k) for k in ("front","side","plan")}
 sections={k:section_segments(mesh,axis=2,offset=0.0) for k in ("ground_xy",)}
 files={}
 for k,v in views.items():
  files[k+".svg"]=_svg_linework(v,v["view_name"],unit)
  files[k+".dxf"]=_dxf(v,unit)
 manifest={"schema":"GAI-DrawingBundle-0.1","geometry_id":geometry_id,"unit":unit,
           "ruleset":RULESET,"source_mesh_sha256":_hash(mesh),
           "views":{k:{"edge_count":len(v["edges"]),"bounds":v["bounds"]} for k,v in views.items()},
           "sections":sections,"files":{k:_file_hash(v) for k,v in files.items()},
           "drawing_status":"GEOMETRY_DERIVED_NOT_CONSTRUCTION_APPROVED",
           "limitations":["No scale-to-paper or sheet layout is asserted.",
                          "No dimensions are promoted to manufacturing dimensions.",
                          "No hidden-line removal, centre lines, annotations or semantic callouts.",
                          "Section plane at z=0 is a default datum, not a verified storey level."]}
 files["drawing-manifest.json"]=json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+"\n"
 return files,manifest
