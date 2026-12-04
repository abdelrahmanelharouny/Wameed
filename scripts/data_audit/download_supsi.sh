#!/usr/bin/env python3
"""Download the SUPSI PV_EL_HDR_BW_Test_DB v1 dataset archive (~1.28 GB) through
Mendeley Data's official public "download all" endpoint.

License: CC BY 4.0 (verified 2026-12-04, docs/datasets/cards/supsi_pv_el_hdr_bw.md)
Source:  https://data.mendeley.com/datasets/pxyzzkbs4b/1 (DOI 10.17632/pxyzzkbs4b.1)

The endpoint 302-redirects to a short-lived signed S3 URL; each attempt
resolves a fresh one, so the download is resumable: re-run this script to
continue a partial file (curl -C -).

Usage: bash scripts/data_audit/download_supsi.sh [target_path]
"""
set -euo pipefail

DATASET_ID="pxyzzkbs4b"
VERSION="1"
TARGET="${1:-data/raw/supsi/PV_EL_HDR_BW_TestDB_v1.zip}"
URL="https://data.mendeley.com/public-api/zip/${DATASET_ID}/download/${VERSION}"

mkdir -p "$(dirname "${TARGET}")"

for attempt in $(seq 1 30); do
  echo "[download_supsi] attempt ${attempt} $(date -u +%Y-%m-%dT%H:%M:%SZ) size=$(wc -c < "${TARGET}" 2>/dev/null || echo 0)"
  if curl -fL --retry 2 --retry-delay 2 -C - \
       --connect-timeout 30 --speed-time 60 --speed-limit 1024 \
       -o "${TARGET}" "${URL}"; then
    echo "[download_supsi] DONE size=$(wc -c < "${TARGET}")"
    exit 0
  fi
  sleep 3
done

echo "[download_supsi] FAILED after 30 attempts" >&2
exit 1
