#!/usr/bin/env bash
# AEROGUARD-GALODO — Idempotent 1-Command Plug-and-Play Setup for Raspberry Pi 5 + Hailo AI HAT+
# Usage: sudo bash scripts/setup_rpi.sh

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_USER="${SUDO_USER:-$(whoami)}"
VENV_DIR="${REPO_DIR}/.venv"
AP_SSID="${AEROGUARD_AP_SSID:-AEROGUARD-SUMBAR}"
AP_PASS="${AEROGUARD_AP_PASS:-AeroGuardSumbar2026!}"
AP_IP="${AEROGUARD_AP_IP:-192.168.50.1/24}"

echo "=== [1/6] Memasang dependensi sistem dasar & memeriksa driver Hailo ==="
apt-get update -qq
apt-get install -y -qq python3-venv python3-pip libgl1 libglib2.0-0 network-manager rsync

if ! command -v hailortcli >/dev/null 2>&1; then
  echo "INFO: hailortcli belum terdeteksi. Memasang paket hailo-all jika tersedia di repo RPi OS..."
  apt-get install -y -qq hailo-all || echo "PERINGATAN: hailo-all belum tersedia; pastikan PCIe Gen3 aktif di /boot/firmware/config.txt."
fi

echo "=== [2/6] Menyiapkan Python virtual environment di ${VENV_DIR} ==="
if [ ! -d "${VENV_DIR}" ]; then
  sudo -u "${SERVICE_USER}" python3 -m venv --system-site-packages "${VENV_DIR}"
fi
sudo -u "${SERVICE_USER}" "${VENV_DIR}/bin/pip" install -q --upgrade pip
sudo -u "${SERVICE_USER}" "${VENV_DIR}/bin/pip" install -q -r "${REPO_DIR}/edge/requirements-edge.txt"
sudo -u "${SERVICE_USER}" "${VENV_DIR}/bin/pip" install -q -r "${REPO_DIR}/backend/requirements-api.txt"

echo "=== [3/6] Membuat konfigurasi .env lapangan (rpi_field + hailo) secara idempoten ==="
if [ ! -f "${REPO_DIR}/.env" ]; then
  cp "${REPO_DIR}/.env.example" "${REPO_DIR}/.env"
  sed -i 's/^APP_ENV=.*/APP_ENV=rpi_field/' "${REPO_DIR}/.env"
  sed -i 's/^INFERENCE_BACKEND=.*/INFERENCE_BACKEND=hailo/' "${REPO_DIR}/.env"
  sed -i 's|^MODEL_PATH=.*|MODEL_PATH=models/galodo_seg.hef|' "${REPO_DIR}/.env"
  chown "${SERVICE_USER}:${SERVICE_USER}" "${REPO_DIR}/.env"
  echo "File .env lapangan dibuat."
else
  echo "File .env sudah ada — dilewati agar tidak menimpa konfigurasi pengguna."
fi

mkdir -p "${REPO_DIR}/data/incoming" "${REPO_DIR}/data/storage"
chown -R "${SERVICE_USER}:${SERVICE_USER}" "${REPO_DIR}/data"

echo "=== [4/6] Konfigurasi Offline Wi-Fi Access Point (${AP_SSID} @ ${AP_IP}) ==="
if command -v nmcli >/dev/null 2>&1; then
  if ! nmcli -t -f NAME connection show | grep -qx "${AP_SSID}"; then
    nmcli connection add type wifi ifname wlan0 mode ap con-name "${AP_SSID}" ssid "${AP_SSID}" \
      ipv4.method shared ipv4.addresses "${AP_IP}" \
      wifi-sec.key-mgmt wpa-psk wifi-sec.psk "${AP_PASS}" || true
  fi
  nmcli connection modify "${AP_SSID}" connection.autoconnect yes || true
  echo "Profil Wi-Fi AP '${AP_SSID}' terkonfigurasi."
else
  echo "PERINGATAN: nmcli tidak ditemukan; konfigurasi Wi-Fi AP dilewati."
fi

echo "=== [5/6] Memasang layanan systemd + udev auto-ingest USB 3.0 MicroSD Card Reader ==="
chmod +x "${REPO_DIR}/scripts/sd_ingest.sh"
sed -e "s|__REPO_DIR__|${REPO_DIR}|g" \
  "${REPO_DIR}/scripts/systemd/aeroguard-sd-ingest@.service" >/etc/systemd/system/aeroguard-sd-ingest@.service

cat <<EOF >/etc/udev/rules.d/99-aeroguard-sd.rules
ACTION=="add", SUBSYSTEM=="block", SUBSYSTEMS=="usb", KERNEL=="sd[a-z][0-9]", TAG+="systemd", ENV{SYSTEMD_WANTS}="aeroguard-sd-ingest@%k.service"
EOF
udevadm control --reload-rules || true

echo "=== [6/6] Memasang & mengaktifkan layanan systemd terpisah (Edge + Web-GIS API) ==="
sed -e "s|__REPO_DIR__|${REPO_DIR}|g" -e "s|__USER__|${SERVICE_USER}|g" \
  "${REPO_DIR}/scripts/systemd/aeroguard-edge.service" >/etc/systemd/system/aeroguard-edge.service
sed -e "s|__REPO_DIR__|${REPO_DIR}|g" -e "s|__USER__|${SERVICE_USER}|g" \
  "${REPO_DIR}/scripts/systemd/aeroguard-api.service" >/etc/systemd/system/aeroguard-api.service

systemctl daemon-reload
systemctl enable aeroguard-edge.service aeroguard-api.service
systemctl restart aeroguard-edge.service aeroguard-api.service

echo ""
echo "=== SETUP AEROGUARD-GALODO SELESAI ==="
echo "Dashboard Offline Web-GIS aktif di: http://192.168.50.1:8000"
echo "Cek status layanan: systemctl status aeroguard-edge aeroguard-api"
