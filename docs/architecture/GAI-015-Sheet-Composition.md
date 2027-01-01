# GAI-015 — Sheet IR and drawing-set composition v0.1

## Purpose
Compose reviewed view assets and drawing metadata into a deterministic multi-sheet index and page-layout package, preserving the repository drawing-number convention.

## Sheet IR
- Page dimensions are explicit millimetres; orientation derives from dimensions.
- Each viewport has a unique ID, explicit rectangle, scale metadata, source geometry ID and safe relative asset reference.
- Title block requires drawing number, drawing name, format, author and basis; project, revision, date, grade, unit and scale are retained.
- Inferred level/category basis must be visibly labelled as inferred.

## Drawing-set gate
Sheet IDs and drawing numbers must be unique. Title-block essentials and viewport asset references must exist. The conventions registry must provide a drawing-number grammar. Export includes one SVG layout per sheet, a drawing-set index and a SHA-256 manifest.

## Limitations
SVG pages contain frames, viewport boxes and asset references; referenced view assets are not embedded. Scale is metadata only and does not transform linework to paper scale. No PDF, hidden-line removal, automatic dimensions, tolerances, structural approval or fabrication release is claimed. Status remains REFERENCE_LAYOUT_NOT_CONSTRUCTION_APPROVED.
