#!/bin/bash
set -euo pipefail

sudo podman build --pull --no-cache --target test .
sudo podman build -t tfasz/ovpn .
sudo podman run -t --rm=true tfasz/ovpn bash -c "set -e; ovpn_genconfig vpn.example.com; ovpn_initpki; ovpn_version" > versions.txt
