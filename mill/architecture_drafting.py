"""GAI-014 drafting primitives: explicit centre lines, section hatching and callouts.

This module formats reviewed drafting inputs. It does not infer architectural meaning.
"""
from __future__ import annotations
import math

LINE_STYLES={"visible":"CONTINUOUS","hidden":"DASHED","centre":"CENTER","section":"CONTINUOUS","reference":"DASHED"}
def _point(p):
 if not isinstance(p,(list,tuple)) or len(p)!=2 or any(not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) for v in p):
  raise ValueError("finite 2D point required")
 return (float(p[0]),float(p[1]))
def _refs(refs):
 if not isinstance(refs,list) or not refs or any(not isinstance(x,str) or not x.strip() for x in refs):
  raise ValueError("non-empty source_refs required")
 return list(dict.fromkeys(refs))
def centreline(line_id,start,end,source_refs,unit,approval="pending",reviewer=None):
 a,b=_point(start),_point(end)
 if math.dist(a,b)<=1e-12:raise ValueError("centreline length must be positive")
 if unit not in ("m","mm","cm","ft","in"):raise ValueError("explicit supported unit required")
 if approval not in ("pending","human_confirmed","verified"):raise ValueError("invalid approval")
 if approval in ("human_confirmed","verified") and not reviewer:raise ValueError("reviewer required for approved centreline")
 return {"id":line_id,"kind":"centreline","start":list(a),"end":list(b),"unit":unit,
         "line_style":LINE_STYLES["centre"],"source_refs":_refs(source_refs),
         "approval":approval,"reviewer":reviewer,
         "status":"FORMAL" if approval in ("human_confirmed","verified") else "REFERENCE_ONLY"}
def _orient(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def _intersects(a,b,c,d,eps=1e-12):
 o1,o2,o3,o4=_orient(a,b,c),_orient(a,b,d),_orient(c,d,a),_orient(c,d,b)
 return ((o1>eps and o2< -eps) or (o1< -eps and o2>eps)) and ((o3>eps and o4< -eps) or (o3< -eps and o4>eps))
def section_hatch(region_id,polygon,spacing,angle_deg,source_refs,unit):
 pts=[_point(p) for p in polygon]
 if len(pts)<4 or pts[0]!=pts[-1]:raise ValueError("closed polygon with at least three vertices required")
 if spacing<=0 or not math.isfinite(spacing) or not math.isfinite(angle_deg):raise ValueError("positive finite spacing and angle required")
 if unit not in ("m","mm","cm","ft","in"):raise ValueError("explicit supported unit required")
 n=len(pts)-1
 area=sum(pts[i][0]*pts[i+1][1]-pts[i+1][0]*pts[i][1] for i in range(n))/2
 if abs(area)<=1e-12:raise ValueError("polygon area must be nonzero")
 for i in range(n):
  for j in range(i+1,n):
   if j in (i,i+1) or (i==0 and j==n-1):continue
   if _intersects(pts[i],pts[i+1],pts[j],pts[j+1]):raise ValueError("self-intersecting polygon")
 theta=math.radians(angle_deg);u=(math.cos(theta),math.sin(theta));v=(-u[1],u[0])
 # Rotate polygon into hatch coordinates: x along hatch, y normal to hatch.
 q=[(p[0]*u[0]+p[1]*u[1],p[0]*v[0]+p[1]*v[1]) for p in pts]
 lo=min(p[1] for p in q);hi=max(p[1] for p in q)
 lines=[];k0=math.ceil(lo/spacing);k1=math.floor(hi/spacing)
 for k in range(k0,k1+1):
  y=k*spacing;xs=[]
  for i in range(n):
   a,b=q[i],q[i+1]
   if (a[1]<=y<b[1]) or (b[1]<=y<a[1]):
    xs.append(a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]))
  xs.sort()
  for i in range(0,len(xs)-1,2):
   if xs[i+1]-xs[i]<=1e-12:continue
   a=(xs[i]*u[0]+y*v[0],xs[i]*u[1]+y*v[1]);b=(xs[i+1]*u[0]+y*v[0],xs[i+1]*u[1]+y*v[1])
   lines.append({"start":list(a),"end":list(b)})
 return {"id":region_id,"kind":"section_hatch","polygon":[list(p) for p in pts],
         "spacing":float(spacing),"angle_deg":float(angle_deg),"unit":unit,
         "line_style":LINE_STYLES["section"],"segments":lines,
         "source_refs":_refs(source_refs),"status":"GEOMETRY_REGION_HATCH_ONLY",
         "warning":"Hatching represents only the supplied closed region; it does not identify material or structural cut status."}
def callout(callout_id,target,text,source_refs,approval="pending",reviewer=None):
 p=_point(target)
 if not isinstance(text,str) or not text.strip():raise ValueError("callout text required")
 if approval not in ("pending","human_confirmed","verified"):raise ValueError("invalid approval")
 if approval in ("human_confirmed","verified") and not reviewer:raise ValueError("reviewer required")
 return {"id":callout_id,"kind":"callout","target":list(p),"text":text,
         "source_refs":_refs(source_refs),"approval":approval,"reviewer":reviewer,
         "status":"FORMAL" if approval in ("human_confirmed","verified") else "REFERENCE_ONLY",
         "warning":None if approval in ("human_confirmed","verified") else "UNREVIEWED_CALLOUT"}
def validate_primitives(primitives,known_source_refs):
 issues=[];ids=set()
 for i,p in enumerate(primitives):
  if not p.get("id") or p["id"] in ids:issues.append({"index":i,"code":"MISSING_OR_DUPLICATE_ID"})
  ids.add(p.get("id"))
  for ref in p.get("source_refs",[]):
   if ref not in known_source_refs:issues.append({"index":i,"code":"UNKNOWN_SOURCE_REFERENCE","ref":ref})
  if p.get("approval") in ("human_confirmed","verified") and not p.get("reviewer"):
   issues.append({"index":i,"code":"APPROVAL_WITHOUT_REVIEWER"})
 return {"valid":not issues,"issues":issues}
