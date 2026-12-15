#!/usr/bin/env bash
# System part of targets.genericLinux.gpu on SteamOS (idempotent).
# Run once after the first `home-manager switch`, and again whenever switch warns
# "GPU drivers require an update".
set -euo pipefail

CURRENT_HOME="${XDG_STATE_HOME:-$HOME/.local/state}/home-manager/gcroots/current-home"
DRIVER_LINK=/run/opengl-driver
TMPFILES_CONF=/etc/tmpfiles.d/non-nixos-gpu.conf
KEEP_CONF=/etc/atomic-update.conf.d/non-nixos-gpu.conf

ok()   { printf '\033[32m✓\033[0m %s\n' "$*"; }
skip() { printf '\033[33m→\033[0m %s (already done)\n' "$*"; }
die()  { printf '\033[31m✗\033[0m %s\n' "$*" >&2; exit 1; }

# Home Manager updates current-home at the end of generation activation.
generation=$(readlink -e -- "$CURRENT_HOME") ||
  die "No active Home Manager generation — run home-manager switch first"
setup=$(readlink -e -- "$generation/home-path/bin/non-nixos-gpu-setup") &&
  [[ "$setup" == /nix/store/*/bin/non-nixos-gpu-setup && -x "$setup" ]] ||
  die "non-nixos-gpu-setup not found in the active Home Manager generation"

# Read the expected driver link target from this installer's tmpfiles rule.
store_conf="${setup%/bin/non-nixos-gpu-setup}/lib/tmpfiles.d/non-nixos-gpu.conf"
expected_driver=$(awk -v path="$DRIVER_LINK" '$1 == "L+" && $2 == path && NF == 7 { print $7 }' "$store_conf") &&
  [[ "$expected_driver" == /nix/store/* && -d "$expected_driver" ]] ||
  die "Could not determine the driver path from $store_conf"

# The installer updates the boot-time rule and applies it with systemd-tmpfiles.
sudo "$setup"
[[ "$(readlink -- "$TMPFILES_CONF")" == "$store_conf" ]] ||
  die "$TMPFILES_CONF does not point to $store_conf"
[[ "$(readlink -- "$DRIVER_LINK")" == "$expected_driver" ]] ||
  die "$DRIVER_LINK does not point to $expected_driver"

# A SteamOS (RAUC) update wipes the /etc overlay except for paths in the keep-list.
# /etc/tmpfiles.d/ is not in the base list — without this entry /run/opengl-driver is
# gone after an update and Nix GUI apps lose the GPU. nix-installer does the same for
# its own /etc/tmpfiles.d/nix-daemon.conf.
if [[ "$(cat "$KEEP_CONF" 2>/dev/null)" == "$TMPFILES_CONF" ]]; then
  skip "$KEEP_CONF"
else
  printf '%s\n' "$TMPFILES_CONF" | sudo install -D -m 644 /dev/stdin "$KEEP_CONF"
  [[ "$(cat "$KEEP_CONF")" == "$TMPFILES_CONF" ]] ||
    die "$KEEP_CONF does not contain $TMPFILES_CONF"
  ok "Wrote $KEEP_CONF"
fi

[[ "$(readlink -e -- "$CURRENT_HOME")" == "$generation" ]] ||
  die "The Home Manager generation changed — run nix-gpu-setup again"
ok "$DRIVER_LINK → $expected_driver"
