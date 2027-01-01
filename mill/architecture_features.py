# -*- coding: utf-8 -*-
"""GAI-011 deterministic, evidence-linked geometric feature extraction."""
from __future__ import annotations
import hashlib, json, math
from collections import Counter
from mill.architecture_geometry import _jacobi_eigen_symmetric, _cross, _dot, _sub, _norm

RULESET_ID = "GAI-011-geometric-features"
RULESET_VERSION = "0.1.0"

def _unit(v):
    n=_norm(v)
    if n<=1e-15: raise ValueError("cannot normalize zero vector")
    return tuple(x/n for x in v)

def _canonical_hash(value):
    raw=json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def _convex_hull(points):
    pts=sorted(set((float(p[0]),float(p[1])) for p in points))
    if len(pts)<=1:return pts
    def cross2(o,a,b):return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    lower=[]
    for p in pts:
        while len(lower)>=2 and cross2(lower[-2],lower[-1],p)<=1e-14:lower.pop()
        lower.append(p)
    upper=[]
    for p in reversed(pts):
        while len(upper)>=2 and cross2(upper[-2],upper[-1],p)<=1e-14:upper.pop()
        upper.append(p)
    return lower[:-1]+upper[:-1]

def _polygon_area(poly):
    if len(poly)<3:return 0.0
    return abs(sum(poly[i][0]*poly[(i+1)%len(poly)][1]-poly[(i+1)%len(poly)][0]*poly[i][1]
                   for i in range(len(poly)))*0.5)

def _basis(axis):
    seed=min(((1.,0.,0.),(0.,1.,0.),(0.,0.,1.)),key=lambda v:abs(_dot(v,axis)))
    u=_unit(_cross(axis,seed)); v=_unit(_cross(axis,u))
    return u,v

def _section(points,faces,axis,origin,level,tolerance):
    hits=[]
    for fi,f in enumerate(faces):
        tri=[points[i] for i in f]
        ds=[_dot(_sub(p,origin),axis)-level for p in tri]
        local=[]
        for k in range(3):
            a,b=tri[k],tri[(k+1)%3]; da,db=ds[k],ds[(k+1)%3]
            if abs(da)<=tolerance:local.append(a)
            if (da < -tolerance and db > tolerance) or (da > tolerance and db < -tolerance):
                t=da/(da-db);local.append(tuple(a[j]+t*(b[j]-a[j]) for j in range(3)))
        for p in local:
            if not any(_norm(_sub(p,q))<=tolerance for q in hits):hits.append(p)
    if len(hits)<3:return {"level":level,"intersection_point_count":len(hits),"status":"insufficient_intersection"}
    u,v=_basis(axis)
    projected=[(_dot(_sub(p,origin),u),_dot(_sub(p,origin),v)) for p in hits]
    hull=_convex_hull(projected)
    if len(hull)<3:return {"level":level,"intersection_point_count":len(hits),"status":"degenerate_section"}
    return {"level":level,"intersection_point_count":len(hits),"status":"sampled",
            "projected_bbox":{"min":[min(p[k] for p in projected) for k in (0,1)],
                              "max":[max(p[k] for p in projected) for k in (0,1)]},
            "convex_hull_area_upper_bound":_polygon_area(hull),
            "convex_hull_perimeter":sum(math.dist(hull[i],hull[(i+1)%len(hull)]) for i in range(len(hull))),
            "convex_hull_vertex_count":len(hull)}

def analyze_geometric_features(mesh, section_samples=5, tolerance=None):
    points=mesh.get("points"); faces=mesh.get("triangles")
    if not isinstance(points,list) or not points or not isinstance(faces,list) or not faces:
        raise ValueError("non-empty points and triangles are required")
    for p in points:
        if not isinstance(p,(list,tuple)) or len(p)!=3 or not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in p):
            raise ValueError("all vertices must be finite vec3 values")
    n=len(points); edges=Counter(); valid=[]
    for fi,f in enumerate(faces):
        if not isinstance(f,(list,tuple)) or len(f)!=3 or any(not isinstance(i,int) or isinstance(i,bool) or i<0 or i>=n for i in f) or len(set(f))!=3:
            raise ValueError("invalid triangle at index %d"%fi)
        a,b,c=(points[i] for i in f)
        if _norm(_cross(_sub(b,a),_sub(c,a)))>1e-15:valid.append((fi,f))
        for x,y in ((f[0],f[1]),(f[1],f[2]),(f[2],f[0])):edges[tuple(sorted((x,y)))]+=1
    centroid=tuple(sum(p[k] for p in points)/n for k in range(3))
    cov=[[sum((p[i]-centroid[i])*(p[j]-centroid[j]) for p in points)/n for j in range(3)] for i in range(3)]
    eig,axes=_jacobi_eigen_symmetric(cov)
    axis=_unit(axes[0])
    projections=[_dot(_sub(p,centroid),axis) for p in points]
    lo,hi=min(projections),max(projections)
    span=hi-lo
    tol=float(tolerance) if tolerance is not None else max(span*1e-8,1e-10)
    if not math.isfinite(tol) or tol<=0:raise ValueError("tolerance must be finite and positive")
    if not isinstance(section_samples,int) or section_samples<2 or section_samples>101:raise ValueError("section_samples must be an integer in [2,101]")
    sections=[]
    for i in range(1,section_samples+1):
        level=lo+span*i/(section_samples+1) if span>0 else lo
        sections.append(_section(points,[f for _,f in valid],axis,centroid,level,tol))
    boundary=[list(e) for e,count in sorted(edges.items()) if count==1]
    nonmanifold=[list(e) for e,count in sorted(edges.items()) if count>2]
    # Face normals are observations, not semantic surfaces.
    normals=[]
    for fi,f in valid:
        a,b,c=(points[i] for i in f)
        normals.append({"face_index":fi,"normal":list(_unit(_cross(_sub(b,a),_sub(c,a))))})
    report={
      "ruleset":{"id":RULESET_ID,"version":RULESET_VERSION},
      "source_mesh_sha256":_canonical_hash({"points":points,"triangles":faces}),
      "principal_axis":{"direction":list(axis),"centroid":list(centroid),
                        "projection_range":[lo,hi],"span":span,
                        "pca_eigenvalues":eig},
      "sections":{"sampling_method":"uniform_along_first_PCA_axis",
                  "tolerance":tol,"samples":sections,
                  "warning":"Convex-hull area/perimeter are bounds/descriptors, not exact concave section measurements."},
      "surface_observations":{"valid_face_count":len(valid),"degenerate_face_count":len(faces)-len(valid),
                              "face_normals":normals},
      "topology_observations":{"boundary_edge_count":len(boundary),"boundary_edges":boundary,
                               "nonmanifold_edge_count":len(nonmanifold),"nonmanifold_edges":nonmanifold},
      "limitations":["PCA axis is not a building/world up direction.",
                     "Section samples can miss small holes, grooves and local details between sample planes.",
                     "Boundary edges do not by themselves identify doors, windows or openings.",
                     "Face normals do not identify material, load path or construction function.",
                     "No feature is automatically labelled as a beam, column, joint, hole or mortise."]
    }
    report["feature_set_sha256"]=_canonical_hash(report)
    return report

def build_feature_records(report, geometry_id):
    if not isinstance(geometry_id,str) or not geometry_id:raise ValueError("geometry_id required")
    records=[]
    def add(kind, data, evidence):
        fid="GF-"+_canonical_hash({"geometry_id":geometry_id,"kind":kind,"data":data,"evidence":evidence})[:20]
        records.append({"feature_id":fid,"geometry_id":geometry_id,"kind":kind,
                        "data":data,"evidence":evidence,"status":"observed",
                        "ruleset":report["ruleset"],"review_state":"pending"})
    add("principal_axis",report["principal_axis"],{"source_mesh_sha256":report["source_mesh_sha256"]})
    for i,s in enumerate(report["sections"]["samples"]):
        add("cross_section_sample",s,{"sample_index":i,"source_mesh_sha256":report["source_mesh_sha256"]})
    add("boundary_edges",{"count":report["topology_observations"]["boundary_edge_count"],
                          "edges":report["topology_observations"]["boundary_edges"]},
        {"source_mesh_sha256":report["source_mesh_sha256"]})
    return records
