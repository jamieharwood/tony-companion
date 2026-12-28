#!/usr/bin/env bash
# Pair a Bluetooth speakerphone. Defaults to the Cyber Acoustics CA Essential SP-2000
# which advertises as "CA Essential SP". A MAC address or other name may be passed in.
set -euo pipefail

DEFAULT_NAME="CA Essential SP"
TARGET="${1:-$DEFAULT_NAME}"
SCAN_SECONDS="${SCAN_SECONDS:-12}"

need() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

need bluetoothctl

echo "==> Powering Bluetooth adapter"
rfkill unblock bluetooth || true
bluetoothctl power on
bluetoothctl agent on || true
bluetoothctl default-agent || true
bluetoothctl pairable on
bluetoothctl discoverable on

is_mac() {
  [[ "$1" =~ ^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$ ]]
}

MAC=""
if is_mac "${TARGET}"; then
  MAC="${TARGET}"
  echo "==> Using MAC ${MAC}"
else
  echo "==> Scanning ${SCAN_SECONDS}s for '${TARGET}'"
  bluetoothctl --timeout "${SCAN_SECONDS}" scan on || true
  MAC="$(bluetoothctl devices | awk -v name="${TARGET}" 'BEGIN{IGNORECASE=1} index(tolower($0), tolower(name)) {print $2; exit}')"
  if [[ -z "${MAC}" ]]; then
    echo "Could not find a device matching '${TARGET}'." >&2
    echo "Put the SP-2000 in Bluetooth pairing mode (source button on BT) and retry." >&2
    echo "Or pass a MAC: $0 AA:BB:CC:DD:EE:FF" >&2
    bluetoothctl devices || true
    exit 1
  fi
  echo "==> Found ${TARGET} at ${MAC}"
fi

echo "==> Pairing, trusting, and connecting ${MAC}"
bluetoothctl pair "${MAC}" || true
bluetoothctl trust "${MAC}"
bluetoothctl connect "${MAC}"

echo "==> Selecting the Hands-Free (HFP) profile"
if command -v wpctl >/dev/null 2>&1; then
  wpctl status || true
  # Prefer a source/sink whose name matches the speakerphone.
  SOURCE_ID="$(wpctl status | awk 'BEGIN{IGNORECASE=1} /CA Essential|SP-2000|bluez/ {print $1}' | tr -d '.' | head -n1 || true)"
  if [[ -n "${SOURCE_ID}" ]]; then
    wpctl set-default "${SOURCE_ID}" || true
  fi
fi

if command -v pactl >/dev/null 2>&1; then
  CARD="$(pactl list cards short | awk 'BEGIN{IGNORECASE=1} /bluez|ca_essential|sp-2000|sp2000/ {print $2; exit}')"
  if [[ -n "${CARD}" ]]; then
    echo "Setting card ${CARD} to headset_head_unit (HFP)"
    pactl set-card-profile "${CARD}" headset_head_unit || \
      pactl set-card-profile "${CARD}" handsfree_head_unit || true
  fi
  SINK="$(pactl list sinks short | awk 'BEGIN{IGNORECASE=1} /bluez|ca.essential|sp-2000/ {print $2; exit}')"
  SOURCE="$(pactl list sources short | awk 'BEGIN{IGNORECASE=1} /bluez|ca.essential|sp-2000/ {print $2; exit}')"
  if [[ -n "${SINK}" ]]; then
    pactl set-default-sink "${SINK}" || true
  fi
  if [[ -n "${SOURCE}" ]]; then
    pactl set-default-source "${SOURCE}" || true
  fi
fi

echo "==> Enabling reconnect on boot"
UNIT_DIR="/etc/systemd/system"
RECONNECT_UNIT="${UNIT_DIR}/tony-bt-reconnect.service"
cat > "${RECONNECT_UNIT}" <<EOF
[Unit]
Description=Reconnect Tony Bluetooth speakerphone
After=bluetooth.service
Wants=bluetooth.service

[Service]
Type=oneshot
ExecStart=/usr/bin/bluetoothctl connect ${MAC}
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

if command -v systemctl >/dev/null 2>&1; then
  systemctl daemon-reload
  systemctl enable tony-bt-reconnect.service || true
fi

echo
echo "Bluetooth speakerphone ${MAC} is paired and trusted."
echo "USB remains preferred when the SP-2000 is plugged in and switched to USB mode."
bluetoothctl info "${MAC}" || true
