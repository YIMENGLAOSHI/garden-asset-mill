# -*- coding: utf-8 -*-
"""ArchitectureIR v0.2 helpers for external Geometry Payload references."""
from __future__ import annotations
import copy
import re

VERSION = "0.2.0"
_SHA = re.compile(r"^[a-fA-F0-9]{64}$")

class ArchitectureIRV02Error(ValueError):
    pass

def upgrade_v01_to_v02(document):
    """Lossless envelope upgrade; adds empty payload refs without inventing geometry."""
    if not isinstance(document, dict) or document.get("schema_version") != "0.1.0":
        raise ArchitectureIRV02Error("expected ArchitectureIR 0.1.0 document")
    upgraded = copy.deepcopy(document)
    upgraded["schema_version"] = VERSION
    for fact in upgraded.get("geometry_facts", []):
        fact.setdefault("geometry_payload_refs", [])
    return upgraded

def validate_payload_references(document, payload_records):
    """Validate all fact refs against supplied payload records by ID and digest."""
    if not isinstance(document, dict) or document.get("schema_version") != VERSION:
        raise ArchitectureIRV02Error("expected ArchitectureIR 0.2.0")
    if not isinstance(payload_records, list):
        raise ArchitectureIRV02Error("payload_records must be a list")
    by_id = {}
    for record in payload_records:
        if not isinstance(record, dict):
            raise ArchitectureIRV02Error("payload record must be an object")
        pid = record.get("payload_id")
        digest = record.get("content_sha256")
        if not isinstance(pid, str) or not pid or pid in by_id:
            raise ArchitectureIRV02Error("payload IDs must be unique non-empty strings")
        if not isinstance(digest, str) or not _SHA.fullmatch(digest):
            raise ArchitectureIRV02Error("payload %s has invalid digest" % pid)
        by_id[pid] = digest
    errors = []
    seen_refs = set()
    for index, fact in enumerate(document.get("geometry_facts", [])):
        refs = fact.get("geometry_payload_refs", [])
        if not isinstance(refs, list):
            errors.append("geometry_facts[%d].geometry_payload_refs must be an array" % index)
            continue
        for ref in refs:
            if not isinstance(ref, dict):
                errors.append("geometry_facts[%d] contains malformed payload ref" % index)
                continue
            pid, digest = ref.get("payload_id"), ref.get("content_sha256")
            if not isinstance(pid, str) or not isinstance(digest, str):
                errors.append("geometry_facts[%d] payload ref needs payload_id and content_sha256" % index)
                continue
            if pid not in by_id:
                errors.append("geometry_facts[%d] references missing payload %s" % (index, pid))
            elif by_id[pid] != digest:
                errors.append("geometry_facts[%d] payload digest mismatch for %s" % (index, pid))
            key = (index, pid)
            if key in seen_refs:
                errors.append("geometry_facts[%d] duplicate payload ref %s" % (index, pid))
            seen_refs.add(key)
    return {"passed": not errors, "errors": errors,
            "referenced_payload_count": len(seen_refs),
            "provided_payload_count": len(by_id)}
