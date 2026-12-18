# Phase 4 Benchmarks — Imaging Pipeline Latency & Memory

- Date: 2026-12-04 · host: sandbox CPU · numbers = stored-file processing (P50/P95, NFR-003 style)
- **Not** a real-time capture claim: T_capture/T_ingest are Phase 11-12 concerns.

| Corpus | Config | n | end-to-end P50 (ms) | P95 (ms) | per-stage P50 (ms) |
| --- | --- | --- | --- | --- | --- |
| elpv_300px | `elpv.yaml` | 60 | 24.8 | 26.86 | quality:3.02, features:21.73 |
| supsi_3mp_el | `supsi.yaml` | 8 | 1995.89 | 2183.35 | quality:252.73, features:1732.76 |
| synthetic_module_2x3 | `mock_module.yaml` | 20 | 243.33 | 264.18 | - · mem p95 14.5MB |

## Reading
- Cell-level quality+features on 300px cells runs in low milliseconds; SUPSI ~3MP dominates by pixels.
- Full-module path (rectify+grid+structures+cell features) is the heaviest and is the Phase 12 optimization target, not a current real-time claim.

All numbers are stored-file processing on the declared corpora. They do NOT establish real-time capture rates; T_capture/T_ingest belong to Phases 11-12 (NFR-003).
