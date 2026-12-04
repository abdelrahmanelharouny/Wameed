# Camera Comparison Matrix & Procurement Shortlist

**Version:** 0.1 · **Date:** 2026-12-04 · **Rule:** only verified manufacturer specifications; anything unverified is marked TBD. Prices are deliberately omitted until vendor quotes (no invented prices).

## 1. Verified candidates

| Property | **Allied Vision Goldeye G-033 (SWIR TEC1 / TECless)** | **Sony IMX462-based industrial cameras (e.g., The Imaging Source 37 series)** |
| --- | --- | --- |
| Sensor tech | InGaAs SWIR | Silicon CMOS, Sony STARVIS, NIR-enhanced |
| Spectral range | **900–1700 nm** (covers 950–1350 nm Si EL band fully) | Sensor NIR-enhanced; exact QE curve at 1150 nm **TBD from Sony/datasheet** |
| Resolution | 640×512 (0.33 MP) | 2.1 MP (1/2.8-type, FHD class) |
| Pixel size | 15 µm × 15 µm | TBD (datasheet) |
| Bit depth | 14-bit | TBD (camera model dependent) |
| Interface | GigE Vision | USB3 / GigE (model dependent) |
| Frame rate | up to 301 fps full res (Goldeye G-033) | TBD (model dependent) |
| Cooling | TEC1 variant cooled; TECless variant | TBD |
| EL relevance | High QE in SWIR incl. 1150 nm; low resolution limits single-shot cell detail; premium cost class | Low-light/NIR sensitivity designed for night/NIR use; needs QE verification near 1150 nm where Si EL emission tail weakens |
| Sources | alliedvision.com product pages + datasheet PDF (Goldeye_G-033_SWIR_TEC1_DataSheet_en.pdf); distributor listings (1stvision, Edmund Optics) | theimagingsource.com 37-series news (Sony STARVIS IMX462); Sony Semiconductor STARVIS pages |

**Additional verified family references (not yet model-shortlisted):** Teledyne Vision learning material confirms InGaAs cameras cover 900–1700 nm; Hamamatsu lists InGaAs cameras with 950–1700 nm detection for real-time in-line non-destructive inspection.

## 2. Candidate families pending datasheet verification (TBD — no specs claimed)
- Silicon NIR-optimized scientific CCD (e.g., cooled sensors used in EL literature) — verify QE 950–1200 nm + read noise + price class.
- Cooled InGaAs alternatives (Xenics, Raptor OWL series, Hamamatsu) — verify window/cooling/SDK/Linux.

## 3. Decision matrix criteria (weights TBD with EE + budget owner)
1. Verified QE at ≈1150 nm relative to EL signal needs · 2. Read noise/dynamic range for exposure-limited EL · 3. Resolution vs FOV for crack visibility · 4. SDK quality + Linux support + pinned drivers · 5. Trigger support · 6. Total cost incl. lens+mount+enclosure · 7. Availability/lead time.

## 4. Shortlist recommendation (pre-G2, non-binding)
1. **First evaluation target:** IMX462-class silicon NIR camera — lowest cost/risk path to test the full chain; **must pass HW-015 evaluation test** on real EL samples before any commitment.
2. **Upgrade path:** Goldeye G-033-class InGaAs if silicon QE at ≈1150 nm proves insufficient in the HW-015 test.
3. **No purchase before:** OD-01 closed with datasheet evidence + EE approval (G2) + camera evaluation test executed (HW-015).

## 5. Sources
- Allied Vision Goldeye G-033 product pages & datasheet (alliedvision.com)
- The Imaging Source 37-series announcement (theimagingsource.com, Dec 2021)
- Sony Semiconductor STARVIS product pages (sony-semicon.com)
- Teledyne Vision "InGaAs Cameras: The Basics"; Hamamatsu InGaAs cameras catalog pages
