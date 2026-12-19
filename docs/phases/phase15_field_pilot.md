# Phase 15 — Field Pilot

**Status:** field-pilot protocol and readiness validator implemented; no field pilot has been authorized or executed.

## Purpose

This phase defines the evidence and sign-off package required before any site pilot. It
does not grant permission to work at a site, operate electrical equipment, connect to live
systems, bypass site controls or replace the site's competent safety authority.

## Mandatory pre-flight package

Run:

```bash
python scripts/validate_phase15_pilot.py \
  --manifest configs/pilot/field_pilot_gate.template.json \
  --output reports/phase15-pilot-readiness.json
```

The supplied template is deliberately incomplete and must return `BLOCKED`. A completed
manifest must include:

- Site identity, named responsible roles, dates and site authorization.
- Documented site risk assessment, approved safe-work method, site isolation/LOTO plan,
  emergency/stop-work arrangements, competent operator training and required PPE evidence.
- Inspection-only system scope. Wameed must not energize or control electrical equipment;
  all site and electrical authority stays with the authorized human operators.
- Exact camera/edge device/model identities and their SHA-256 artifact references.
- A Phase 12 target-device acceptance report and exact device-profile hash.
- Frozen specimen, annotation and split manifests plus predeclared measurement/annotation
  protocols and per-specimen traceability.
- A separately calibrated reference instrument, unique serial number, calibration
  certificate hash valid through the pilot, independent measurements and uncertainty.
- At least two distinct expert reviewers blinded to model output; disagreement adjudication
  and its evidence hash.
- Pre-registered FP/FN/OOD/review-volume limits frozen before first inspection.
- Site-safety, technical and data-quality sign-offs with evidence references.

## Evaluation protocol

Use a pre-approved specimen sampling plan and preserve specimen IDs from source image
through expert reference and independent measurement. Freeze the held-out test split and
decision thresholds before collecting pilot predictions. Record the model artifact,
firmware/runtime, camera, acquisition configuration, lighting/exposure conditions,
environmental/operating conditions, reference instrument calibration and uncertainty.
Review visual results independently and blind to predictions where possible. Preserve
disagreements and adjudication. Report per-class FP/FN/FPR/FNR, detection recall/AP,
segmentation thin-structure recall, OOD rejection, review burden, confidence calibration,
latency and failure/recovery events.

Do not use a model output as the reference measurement for evaluating that same model.
A visual defect candidate is not an electrical continuity measurement. Any power estimate
must remain tied to the separately reviewed measurement protocol and uncertainty.

## Stop-work and safety boundary

Only the site's competent, authorized personnel may approve or perform site work. Follow
the site's own electrical safety procedures, approved isolation and safe-work documents,
training, PPE and emergency response arrangements. Stop the pilot when any approval expires,
instrument calibration is invalid, traceability is lost, device behavior becomes unsafe,
unexpected conditions arise, or any participant invokes stop-work. The Wameed application
is inspection/reporting software only and must not be used as a control or energization
system.

## Validator semantics

The validator checks the completeness and internal consistency of supplied fields and
their SHA-256 evidence references. A `PASS` only means the required package is populated;
it is not a certification that the documents are authentic, technically sufficient, legally
valid or approved by the competent site authority. Those decisions remain external.

Current outcome: **NOT RUN**. No site, safety approvals, target edge system, calibrated
independent reference measurements or expert sign-offs have been provided in this project
session. Therefore no field performance or safety claim is made.
