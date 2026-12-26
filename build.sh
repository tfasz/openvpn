#!/bin/bash
set -euo pipefail

sudo podman build --target test .
sudo podman build -t tfasz/ovpn .
