#!/usr/bin/env bash
# Raspberry Pi OS Bookworm setup for Tony Desk Companion + HyperPixel 4.0 Touch.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_TXT="/boot/firmware/config.txt"
OVERLAY="dtoverlay=vc4-kms-dpi-hyperpixel4"
SERVICE_SRC="${ROOT}/scripts/tony-companion.service"
SERVICE_DST="/etc/systemd/system/tony-companion.service"
VENV="${ROOT}/.venv"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Please run as root: sudo $0" >&2
  exit 1
fi

echo "==> Enabling HyperPixel 4.0 DPI overlay"
if [[ -f "${CONFIG_TXT}" ]]; then
  if ! grep -qxF "${OVERLAY}" "${CONFIG_TXT}"; then
    printf "\n# Tony Desk Companion / Pimoroni HyperPixel 4.0\n%s\n" "${OVERLAY}" >> "${CONFIG_TXT}"
    echo "Added ${OVERLAY} to ${CONFIG_TXT}"
  else
    echo "HyperPixel overlay already present"
  fi
else
  echo "WARNING: ${CONFIG_TXT} not found. Add ${OVERLAY} manually." >&2
fi

echo "==> Installing apt packages"
apt-get update
apt-get install -y \
  python3-pygame \
  python3-venv \
  python3-pip \
  python3-numpy \
  pipewire \
  pipewire-pulse \
  wireplumber \
  libspa-0.2-bluetooth \
  bluez \
  libportaudio2 \
  portaudio19-dev \
  alsa-utils \
  git

echo "==> Creating Python virtualenv"
if [[ ! -d "${VENV}" ]]; then
  python3 -m venv --system-site-packages "${VENV}"
fi
# shellcheck disable=SC1091
source "${VENV}/bin/activate"
pip install --upgrade pip
pip install -r "${ROOT}/requirements.txt"

if [[ ! -f "${ROOT}/.env" && -f "${ROOT}/.env.example" ]]; then
  cp "${ROOT}/.env.example" "${ROOT}/.env"
  echo "Created ${ROOT}/.env from the example file. Edit secrets before starting."
fi

echo "==> Installing systemd unit"
install -m 0644 "${SERVICE_SRC}" "${SERVICE_DST}"
systemctl daemon-reload
systemctl enable tony-companion.service

echo
echo "Setup complete."
echo "1. Reboot so the HyperPixel overlay takes effect: sudo reboot"
echo "2. Pair the speakerphone: sudo ${ROOT}/scripts/pair-bluetooth.sh"
echo "   USB mode is recommended: plug the SP-2000 into a Pi USB-A port and set its source button to USB."
echo "3. Edit ${ROOT}/.env with the bridge URL and Cloudflare Access placeholders."
echo "4. Start the desk unit: sudo systemctl start tony-companion.service"
