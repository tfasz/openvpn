# OpenVPN Docker Container

![Build Status](https://img.shields.io/github/actions/workflow/status/tfasz/openvpn/build-test-image.yml?branch=main&label=Build%20Status)
![Latest Release](https://img.shields.io/github/v/release/tfasz/openvpn?label=Latest+Release)
![GHCR Total Pulls](https://img.shields.io/badge/dynamic/json?url=https://raw.githubusercontent.com/tfasz/openvpn/refs/heads/main/ghcr-stats.json&query=downloads_compact&label=GHCR+Total+Pulls)


An OpenVPN server in a Docker container with regular updates and secure defaults.

While [Wireguard](https://www.wireguard.com/) has become a great replacement, there are still a number of networks which
block its use while OpenVPN on TCP/443 works fine.

## Links

    GitHub Container Registry @ ghcr.io/tfasz/openvpn:latest

## Regular Updates

This project was inspired by https://github.com/kylemanna/docker-openvpn but intends to provide regular updates.
As of 2025, the other project is running an OpenVPN version from 2020. You can confirm with:
```
docker run -it --rm=true --pull=always kylemanna/openvpn openvpn --version
...
OpenVPN 2.4.9 x86_64-alpine-linux-musl [SSL (OpenSSL)] [LZO] [LZ4] [EPOLL] [MH/PKTINFO] [AEAD] built on Apr 20 2020
library versions: OpenSSL 1.1.1g  21 Apr 2020, LZO 2.10
...
```

## Secure Defaults

This project also simplifies and provides secure by default OpenVPN configuration. This takes input from
some other projects and blog posts including:
* https://github.com/Angristan/OpenVPN-install
* https://polansky.co/blog/hardening-openvpn-in-2020/

General security improvements include:
* use ECDSA certificates with prime256v1 curve
* require a minimum of TLS version 1.3
* enforce post-quantum hybrid key exchange (`X25519MLKEM768`, `SecP256r1MLKEM768`, `SecP384r1MLKEM1024`) and 256-bit ciphers by default on new installs (can be disabled with `--no-enforce-pqc` for legacy clients)
* use tls-crypt to authenticate tcp control channel packets
* authenticate packets with `SHA256`
* use modern AEAD ciphers (`AES-256-GCM`, `CHACHA20-POLY1305`, plus `AES-128-GCM` when PQC is not enforced) for data channel
* verify server x509 certificate name matches VPN common name
* harden container runtime by dropping all Linux capabilities except minimal required (`NET_ADMIN`, `SETUID`, `SETGID`), mounting rootfs and `/etc/openvpn` read-only at runtime, setting `no-new-privileges`, mapping `/dev/net/tun` via `devices:`, and dropping privileges to a dedicated `openvpn:openvpn` user/group (`1194:1194`) with `0640` permissions on `config.json` and `crl.pem`

Feel free to suggest corrections, improvements, etc.

# Getting Started

This guide will show you how to use Docker Compose to configure and run your OpenVPN container.

## Configure and Start OpenVPN Server Container
1. Ensure you have Docker and Docker Compose installed and working.
2. Create a directory to manage your VPN server config.
3. Copy the `docker-compose.yml` file from this project your directory.
   * The runtime `openvpn` service mounts `./data:/etc/openvpn:ro` (read-only) with minimal capabilities and publishes only UDP `1194` by default.
   * One-off configuration and PKI commands use the `openvpn-admin` service (under the `admin` profile, so `docker compose up -d` never starts it), which mounts `./data:/etc/openvpn` read-write.
   * If you configure TCP mode (`-t`) or a different port (e.g., TCP `443`), update `ports:` in `docker-compose.yml` (and uncomment `NET_BIND_SERVICE` if binding a port `< 1024`).
4. Generate your OpenVPN server.conf configuration by running (see examples below):

       docker compose run --rm openvpn-admin ovpn_genconfig ...

5. Initalize your PKI to create your CA and server keys:

       docker compose run --rm openvpn-admin ovpn_initpki

6. Start your openvpn container with `docker compose up -d` and review startup logs with `docker logs -f openvpn`.

### Upgrading Existing Installations

Existing deployments generated before container hardening use `user nobody` / `group nogroup` in `data/server.conf` and will continue working as-is (including `ovpn_revokeclient`, which automatically keeps `crl.pem` at `0644` while `group nogroup` is present). To adopt the hardened runtime settings:
* Update `user nobody` / `group nogroup` to `user openvpn` / `group openvpn` in `data/server.conf` (or re-run `ovpn_genconfig`), and tighten `data/config.json` and `data/crl.pem` permissions (`chown root:1194` and `chmod 640`).
* Pass `/dev/net/tun` via `devices:` instead of relying on `CAP_MKNOD` or `--privileged`, then switch `./data` to `:ro` and enable `read_only: true` / `cap_drop: [ALL]`.

### Server Configuration Options

You can view server configuration options by running:

    docker compose run --rm openvpn-admin ovpn_genconfig --help

#### Examples

* listen on UDP port 1194 for the host `vpn.example.com` with DNS 8.8.8.8:

      docker compose run --rm openvpn-admin ovpn_genconfig -d 8.8.8.8 vpn.example.com

* listen on TCP port 1194 for the host `vpn.example.com` with DNS 8.8.8.8 and 8.8.4.4:

      docker compose run --rm openvpn-admin ovpn_genconfig -t -d 8.8.8.8 -d 8.8.4.4 vpn.example.com

* listen on TCP port 443 for the host `vpn.example.com` with DNS 192.168.0.2:

      docker compose run --rm openvpn-admin ovpn_genconfig -t -p 443 -d 192.168.0.2 vpn.example.com

* add notification to a Slack webhook or generic HTTP endpoint (such as [ntfy](https://ntfy.sh/)) for logging client connect/disconnect events (see below for more details):

      docker compose run --rm openvpn-admin ovpn_genconfig ... -s https://hooks.slack.com/...
      docker compose run --rm openvpn-admin ovpn_genconfig ... -n https://ntfy.example.com/openvpn -H "Tags: lock"

* disable strict post-quantum cryptography enforcement (still prefers PQC for modern clients, while allowing classical `prime256v1` fallback for older clients that do not support OpenSSL 3.5+ / ML-KEM):

      docker compose run --rm openvpn-admin ovpn_genconfig --no-enforce-pqc -d 8.8.8.8 vpn.example.com

## Generate Client Config

Once your server is configured you can generate one or more client configurations.

1. Create your client and save the client configuration with:

       docker compose run --rm openvpn-admin ovpn_getclient [CLIENT-NAME] > client.ovpn

This will create the client certificate if it does not yet exist and then output the config file
which can be used by the client to setup the VPN config. If the client already exists it will just
output the config file.

## Revoke Client Config

You can revoke a client certificate by running:

      docker compose run --rm openvpn-admin ovpn_revokeclient [CLIENT-NAME]

## Connect / Disconnect Notifications (Slack & HTTP / ntfy)

You can configure OpenVPN to send asynchronous, fail-open notifications on client connect/disconnect events (notification delivery runs in the background so it never stalls VPN traffic or blocks client connections if the notification endpoint is unreachable):

* **Slack Webhook (`-s` / `--slack-notify`):** Set up a Slack Webhook integration following [their documentation](https://slack.com/help/articles/115005265063-Incoming-webhooks-for-Slack) and pass the Webhook URL when configuring the server.
* **Generic HTTP / ntfy (`-n` / `--notify-url`):** Sends an HTTP `POST` with a plain-text message body and a `Title` header (`OpenVPN Connect` / `OpenVPN Disconnect`), which works out of the box with [ntfy](https://ntfy.sh/) and similar services.
  * Pass optional custom headers with `-H` / `--notify-header "Key: Value"` (repeatable).
  * To avoid storing bearer tokens in `config.json` or shell history, you can instead pass `OVPN_NOTIFY_TOKEN` as an environment variable to the container (automatically sent as `Authorization: Bearer <token>`).

## Backup Data Directory

Your PKI and configuration files will be written to the `data` directory. You should securely backup this folder
to ensure it is not lost in the case of a hard drive failure.

# Build and Release Process

## Building and Testing Locally

The [Dockerfile](Dockerfile) is a multi-stage build which will create a base container image, run
the tests and linting, and then create a final container with the config. This allows you to build the
image, run tests and linting, and create a container image with:

      docker build -t tfasz/ovpn .

## Check for Version Updates

To check for the latest released versions, run the following and see if the `versions.txt` file changes. This
will update the local `versions.txt` file with the current versions so they can be committed to the repository
as versions change. We also merge this version info into the release notes when releases are created.

     ./check-for-updates.sh

## Releases

Releases are tagged with the current year, month, and an incrementing release number.

1. Tag release on `main` branch: `git tag <YYYY-MM-NUM> && git push --tags`

This will build and publish the latest Docker container tagged with that version and release it.
Image will be tagged as: `docker pull ghcr.io/tfasz/openvpn:<TAG>`
