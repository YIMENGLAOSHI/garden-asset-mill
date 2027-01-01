# -*- coding: utf-8 -*-
"""ArchitectureIR v0.1 core invariants and negative injection tests."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill.architecture_ir import (
    ArchitectureIRValidationError,
    assert_valid_architecture_ir,
    canonical_json_digest,
    example_document,
    validate_architecture_ir,
)


class ArchitectureIRTest(unittest.TestCase):
    def test_example_is_valid(self):
        self.assertEqual(validate_architecture_ir(example_document()), [])

    def test_digest_is_deterministic(self):
        doc = example_document()
        self.assertEqual(canonical_json_digest(doc), canonical_json_digest(copy.deepcopy(doc)))

    def test_missing_source_asset_is_rejected(self):
        doc = example_document()
        doc["geometry_facts"][0]["source_asset_id"] = "MISSING"
        self.assertTrue(any("unknown source asset" in e for e in validate_architecture_ir(doc)))

    def test_duplicate_element_identity_is_rejected(self):
        doc = example_document()
        doc["elements"].append(copy.deepcopy(doc["elements"][0]))
        self.assertTrue(any("duplicate id" in e for e in validate_architecture_ir(doc)))

    def test_unknown_geometry_reference_is_rejected(self):
        doc = example_document()
        doc["elements"][0]["geometry_refs"] = ["GEO-MISSING"]
        self.assertTrue(any("unknown geometry" in e for e in validate_architecture_ir(doc)))

    def test_unknown_relation_endpoint_is_rejected(self):
        doc = example_document()
        doc["relations"].append({
            "relation_id": "REL-001", "source_element": "EL-001",
            "target_element": "EL-MISSING", "relation_type": "touches",
            "status": "observed", "evidence_refs": []
        })
        self.assertTrue(any("unknown element" in e for e in validate_architecture_ir(doc)))

    def test_unresolved_evidence_reference_is_rejected(self):
        doc = example_document()
        doc["elements"][0]["class_candidates"][0]["evidence_refs"] = ["EV-MISSING"]
        self.assertTrue(any("unknown evidence" in e for e in validate_architecture_ir(doc)))

    def test_confidence_out_of_range_is_rejected(self):
        doc = example_document()
        doc["elements"][0]["class_candidates"][0]["confidence"] = 1.2
        self.assertTrue(any("expected [0,1]" in e for e in validate_architecture_ir(doc)))

    def test_assert_valid_raises(self):
        doc = example_document()
        doc["schema_version"] = "9.9.9"
        with self.assertRaises(ArchitectureIRValidationError):
            assert_valid_architecture_ir(doc)


if __name__ == "__main__":
    unittest.main()
