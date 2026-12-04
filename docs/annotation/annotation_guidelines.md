# Wameed Annotation Guidelines (v0.1 — draft for annotation-team review)

**Scope:** how Wameed's own annotations are created/verified (native dataset labels are never modified). Reference: master §10.7, §11, §14.1.

## 1. Class definitions & inclusion/exclusion
- Use canonical ontology v1.0.0 (`docs/annotation/ontology_v1.md`). Annotate **observed** classes only; C06 (inferred) is assigned by analysis, not annotation.
- **Crack (B01/B02):** include visible crack lines within cell ROI. Exclude: scratches (B05), finger gaps that are manufacturing pattern, grid-line edges at cell boundary.
- **Dark region (C01):** only within a defined inactive-area criterion relative to cell emission statistics; annotate candidate regions *inside A05 active area*; exclude busbar/finger metallization (A02/A03), cell frame, and global exposure artifacts.
- **Black core (C04):** dark core pattern at cell center; must be distinguished from C01 by expert review; when ambiguous → record both possibilities in ambiguity log, not a forced label.
- **Printing anomalies (B06):** thick lines, misprints, dislocations; when the anomaly clearly interrupts a finger path, additionally annotate C02.

## 2. Mask conventions
- Masks are same-resolution indexed PNGs; 0 = background; class indices come from the ontology ID table (published with each dataset version).
- Crack lines annotated at native resolution; do **not** dilate masks to make them easier to paint — thin-structure fidelity is a metric (thin-crack recall).
- Cell ROI (A01) is annotated first; all defect metrics are ratios over A05 (eligible area), never full-image pixels.
- Busbars/fingers are annotated as structure (A02/A03) and excluded from defect-area numerators.

## 3. Box & polygon conventions
- Boxes: tight bounding rectangle around the defect instance; class = one canonical ID; boxes are NOT masks and never used for area claims.
- Polygons: vertex-accurate for cracks/fragments; closed rings; no self-intersection.

## 4. Background & ROI definition
- Background = everything outside A01 cell boundary (frame, spacing, module background).
- For module-level images, cell extraction (FR-006) defines per-cell ROI; annotations occur on extracted cells with provenance back to the module image.

## 5. Ambiguity handling
- Ambiguous samples go to the **ambiguity log** with free-text reason; a second annotator reviews; disagreements resolved by senior reviewer or left `UNCERTAIN` (never force-resolved to inflate counts).

## 6. Versioning & QA
- Every annotation batch records: annotator ID, date, schema (ontology) version, tool, notes.
- **Inter-annotator agreement** measured on a shared sample set per batch (report per class).
- QA checks (automated, Phase 3 utilities): mask/image size match, class IDs valid vs ontology, ROI non-empty, no busbar pixels inside defect masks for area metrics, class-distribution sanity.

## 7. Dataset-derived annotations
- Native labels (e.g., ELPV probabilities, UCF polygons, PVEL-AD boxes) are used **as published**; canonical mapping is a versioned overlay (`configs/label_mappings/`).
- New Wameed annotations over dataset images create a new annotation artifact version, never an overwrite of native files.
