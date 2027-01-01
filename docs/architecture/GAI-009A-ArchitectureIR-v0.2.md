# GAI-009A — ArchitectureIR v0.2 payload references

ArchitectureIR v0.1 remains unchanged. Version 0.2 adds an optional `geometry_payload_refs` array to each Geometry Fact. Each reference contains a stable `payload_id` and expected `content_sha256`. The actual payload package remains separate, allowing large meshes to be stored and transferred independently.

The upgrade helper performs a lossless envelope upgrade from 0.1.0 and inserts empty reference arrays. It never invents payloads. The reference validator checks uniqueness, existence and digest agreement against separately supplied payload records.

This is a compatibility and contract step, not IFC geometry export. The OpenBIM adapter must still explicitly consume and validate payloads; mesh-to-IFC conversion is a separate capability gate.
