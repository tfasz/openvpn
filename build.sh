#!/bin/bash
set -euo pipefail

OVPN_VERSION="$(git describe --tags --always --dirty 2>/dev/null || echo dev)"
sudo podman build --target test .
sudo podman build --build-arg "OVPN_VERSION=${OVPN_VERSION}" -t tfasz/ovpn .
