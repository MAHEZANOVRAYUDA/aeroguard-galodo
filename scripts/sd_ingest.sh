#!/usr/bin/env bash
# Atomic USB 3.0 MicroSD auto-ingest script invoked by aeroguard-sd-ingest@%k.service
set -euo pipefail

DEV_NAME="${1:?Missing block device name (e.g. sda1)}"
REPO_DIR="${2:?Missing AEROGUARD repository directory}"
MOUNT_POINT="/mnt/aeroguard_sd_${DEV_NAME}"
WATCH_DIR="${REPO_DIR}/data/incoming"

mkdir -p "${MOUNT_POINT}" "${WATCH_DIR}"

cleanup() {
  if mountpoint -q "${MOUNT_POINT}"; then
    umount "${MOUNT_POINT}" || true
  fi
  rmdir "${MOUNT_POINT}" 2>/dev/null || true
}
trap cleanup EXIT

mount -o ro "/dev/${DEV_NAME}" "${MOUNT_POINT}"

# Copy .SRT telemetry files first, then videos via atomic .part -> final rename
for ext in srt SRT mp4 MP4 mov MOV; do
  while IFS= read -r -d '' src_file; do
    base_name="$(basename "${src_file}")"
    dst_final="${WATCH_DIR}/${base_name}"
    dst_part="${WATCH_DIR}/.${base_name}.part"
    if [ ! -f "${dst_final}" ]; then
      cp "${src_file}" "${dst_part}"
      sync "${dst_part}"
      mv "${dst_part}" "${dst_final}"
    fi
  done < <(find "${MOUNT_POINT}" -maxdepth 4 -type f -name "*.${ext}" -print0)
done
