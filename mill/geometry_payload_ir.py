# -*- coding: utf-8 -*-
"""GAI Geometry Payload IR v0.1: content-addressed triangle-mesh payloads."""
from __future__ import annotations
import hashlib, json, math

SCHEMA_VERSION = "0.1.0"
UNITS = {"m", "mm", "cm", "ft", "in", "unknown"}

class GeometryPayloadError(ValueError):
    pass

def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")

def validate_mesh(points, triangles):
    if not isinstance(points, list) or not points:
        raise GeometryPayloadError("points must be a non-empty list")
    for n, p in enumerate(points):
        if not isinstance(p, (list, tuple)) or len(p) != 3 or not all(_finite(x) for x in p):
            raise GeometryPayloadError("point %d must be a finite vec3" % n)
    if not isinstance(triangles, list) or not triangles:
        raise GeometryPayloadError("triangles must be a non-empty list")
    for n, face in enumerate(triangles):
        if not isinstance(face, (list, tuple)) or len(face) != 3:
            raise GeometryPayloadError("face %d must contain three indices" % n)
        if any(not isinstance(i, int) or isinstance(i, bool) or i < 0 or i >= len(points) for i in face):
            raise GeometryPayloadError("face %d has an invalid index" % n)
        if len(set(face)) != 3:
            raise GeometryPayloadError("face %d repeats an index" % n)
    return True

def content_digest(points, triangles):
    value = {"representation":"triangle_mesh",
             "points":[[float(x) for x in p] for p in points],
             "triangles":[[int(i) for i in f] for f in triangles]}
    return hashlib.sha256(_canonical(value)).hexdigest()

def _transform(value):
    if value is None:
        return [[1.,0.,0.,0.],[0.,1.,0.,0.],[0.,0.,1.,0.],[0.,0.,0.,1.]]
    if not isinstance(value, list) or len(value) != 4:
        raise GeometryPayloadError("transform must be 4x4")
    if any(not isinstance(row,list) or len(row)!=4 or not all(_finite(x) for x in row) for row in value):
        raise GeometryPayloadError("transform must contain finite 4-vectors")
    if any(abs(value[3][i]-v)>1e-12 for i,v in enumerate((0.,0.,0.,1.))):
        raise GeometryPayloadError("only affine transforms are supported")
    return [[float(x) for x in row] for row in value]

def build_geometry_payload(payload_id, source_asset_id, source_node_path,
                           points, triangles, unit, coordinate_frame,
                           transform_4x4=None):
    for key, value in (("payload_id",payload_id),("source_asset_id",source_asset_id),
                       ("coordinate_frame",coordinate_frame)):
        if not isinstance(value,str) or not value:
            raise GeometryPayloadError("%s must be non-empty" % key)
    if not isinstance(source_node_path,str):
        raise GeometryPayloadError("source_node_path must be a string")
    if unit not in UNITS:
        raise GeometryPayloadError("unsupported unit")
    validate_mesh(points,triangles)
    p=[[float(x) for x in row] for row in points]
    f=[[int(i) for i in row] for row in triangles]
    return {"payload_id":payload_id,"schema_version":SCHEMA_VERSION,
            "representation":"triangle_mesh","encoding":"inline_json",
            "source_asset_id":source_asset_id,"source_node_path":source_node_path,
            "unit":unit,"coordinate_frame":coordinate_frame,
            "transform_4x4":_transform(transform_4x4),
            "content_sha256":content_digest(p,f),
            "vertex_count":len(p),"face_count":len(f),
            "payload":{"points":p,"triangles":f},
            "immutability":"content-addressed"}

def validate_geometry_payload(record):
    required=("payload_id","schema_version","representation","encoding","source_asset_id",
              "source_node_path","unit","coordinate_frame","transform_4x4",
              "content_sha256","vertex_count","face_count","payload")
    if not isinstance(record,dict) or any(k not in record for k in required):
        raise GeometryPayloadError("payload record missing required fields")
    if record["schema_version"]!=SCHEMA_VERSION or record["representation"]!="triangle_mesh" or record["encoding"]!="inline_json":
        raise GeometryPayloadError("unsupported payload version or representation")
    if record["unit"] not in UNITS:
        raise GeometryPayloadError("unsupported unit")
    _transform(record["transform_4x4"])
    mesh=record["payload"]
    if not isinstance(mesh,dict):
        raise GeometryPayloadError("payload body must be an object")
    p,f=mesh.get("points"),mesh.get("triangles")
    validate_mesh(p,f)
    if record["vertex_count"]!=len(p) or record["face_count"]!=len(f):
        raise GeometryPayloadError("declared counts mismatch")
    if record["content_sha256"]!=content_digest(p,f):
        raise GeometryPayloadError("content SHA-256 mismatch")
    return True

def verify_geometry_fact_reference(fact, payload):
    validate_geometry_payload(payload)
    errors=[]
    checks=(("geometry_sha256","content_sha256"),("source_asset_id","source_asset_id"),
            ("unit","unit"),("source_node_path","source_node_path"))
    for left,right in checks:
        if fact.get(left)!=payload.get(right):
            errors.append("%s mismatch"%left)
    return {"passed":not errors,"errors":errors,"payload_id":payload["payload_id"],
            "content_sha256":payload["content_sha256"]}

def payload_manifest(records):
    by_id={}; by_hash={}
    for record in records:
        validate_geometry_payload(record)
        pid,digest=record["payload_id"],record["content_sha256"]
        if pid in by_id:
            raise GeometryPayloadError("duplicate payload_id: %s"%pid)
        by_id[pid]=record
        by_hash.setdefault(digest,[]).append(pid)
    return {"manifest_version":SCHEMA_VERSION,
            "payloads":[{"payload_id":pid,"content_sha256":by_id[pid]["content_sha256"],
                         "vertex_count":by_id[pid]["vertex_count"],"face_count":by_id[pid]["face_count"]}
                        for pid in sorted(by_id)],
            "deduplication_groups":[{"content_sha256":d,"payload_ids":sorted(ids)}
                                    for d,ids in sorted(by_hash.items()) if len(ids)>1]}
