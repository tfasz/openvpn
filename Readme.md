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
* use ECDSA certificates with prime256v1 curve (with optional passphrase-protected CA keys via `--passphrase` and offline-CA support)
* require a minimum of TLS version 1.3
* enforce post-quantum hybrid key exchange (`X25519MLKEM768`, `SecP256r1MLKEM768`, `SecP384r1MLKEM1024`) and 256-bit ciphers by default on new installs (can be disabled with `--no-enforce-pqc` for legacy clients)
* use per-client `tls-crypt-v2` control-channel keys with pre-TLS revocation checks (`tls-crypt-v2-verify`) by default on new installs (can be disabled with `--no-tls-crypt-v2` for legacy clients; existing installs without `tlsCryptV2` in `config.json` automatically stay on `tls-crypt` until migrated)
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

5. Initialize your PKI to create your CA and server keys (add `--passphrase` to encrypt the CA private key; see [Protecting the CA Private Key](#protecting-the-ca-private-key-passphrase--offline-ca) below):

       docker compose run --rm openvpn-admin ovpn_initpki

6. Start your openvpn container with `docker compose up -d` and review startup logs with `docker logs -f openvpn`.

### Upgrading Existing Installations

Existing deployments generated before container hardening use `user nobody` / `group nogroup` in `data/server.conf` and shared `tls-crypt` (`tlsCryptV2` defaults to `false` when absent from `config.json`), so pulling a newer image continues working without breaking existing clients. To adopt the newer hardening features:
* Update `user nobody` / `group nogroup` to `user openvpn` / `group openvpn` in `data/server.conf` (or re-run `ovpn_genconfig`), and tighten `data/config.json` and `data/crl.pem` permissions (`chown root:1194` and `chmod 640`).
* Pass `/dev/net/tun` via `devices:` instead of relying on `CAP_MKNOD` or `--privileged`, then switch `./data` to `:ro` and enable `read_only: true` / `cap_drop: [ALL]`.
* To migrate an existing PKI from shared `tls-crypt` to per-client `tls-crypt-v2` without regenerating certificates: re-run `ovpn_genconfig` (enables `tlsCryptV2`), generate the server key (`docker compose run --rm openvpn-admin openvpn --genkey tls-crypt-v2-server /etc/openvpn/pki/tls-crypt-v2-server.key && chmod 600 data/pki/tls-crypt-v2-server.key`), re-export each client with `ovpn_getclient <name> > <name>.ovpn` (automatically mints per-client keys without needing `ca.key`), and restart the server.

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

* use legacy shared `tls-crypt` instead of per-client `tls-crypt-v2` (for older OpenVPN clients that do not support `tls-crypt-v2`):

      docker compose run --rm openvpn-admin ovpn_genconfig --no-tls-crypt-v2 -d 8.8.8.8 vpn.example.com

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

## Protecting the CA Private Key (Passphrase & Offline CA)

The running OpenVPN server **never needs the CA private key** (`data/pki/private/ca.key`)—it only needs `ca.crt`, the server cert/key, `tls-crypt.key`, and `crl.pem`. For stronger post-compromise protection, you can encrypt `ca.key` with a passphrase and/or move it off the live VPN host.

### Examples: Passphrase-Protected CA (`--passphrase`)

* Initialize PKI with an interactive CA passphrase prompt (minimum 8 characters; hidden input with confirmation):

      docker compose run --rm openvpn-admin ovpn_initpki --passphrase

* Initialize PKI non-interactively using the `OVPN_CA_PASSPHRASE` environment variable (avoids putting the passphrase in shell history or `ps`):

      docker compose run --rm -e OVPN_CA_PASSPHRASE openvpn-admin ovpn_initpki --passphrase

* Create a new client certificate when `ca.key` is encrypted (`ovpn_getclient` automatically detects the encrypted CA key and prompts on `stderr`, or reads `OVPN_CA_PASSPHRASE` so `stdout` stays clean for `>` redirection):

      docker compose run --rm -e OVPN_CA_PASSPHRASE openvpn-admin ovpn_getclient alice > alice.ovpn

  *(Re-exporting an already-created client does not require the CA key or passphrase.)*

* Revoke a client certificate when `ca.key` is encrypted (prompts interactively on `stderr` or reads `OVPN_CA_PASSPHRASE`):

      docker compose run --rm openvpn-admin ovpn_revokeclient alice

* Encrypt an existing unencrypted `ca.key` in place without regenerating any certificates:

      openssl pkey -in data/pki/private/ca.key -aes256 -out data/pki/private/ca.key.enc
      chmod 600 data/pki/private/ca.key.enc
      mv data/pki/private/ca.key.enc data/pki/private/ca.key

### Offline CA Workflow (Highest Security)

After running `ovpn_initpki` and generating your initial client configs, move `data/pki/private/ca.key` off the VPN server to encrypted offline storage (such as a password manager or offline USB):

      mv data/pki/private/ca.key /path/to/offline-backup/ca.key

The OpenVPN container continues running normally without `ca.key`, and existing clients can still be re-exported with `ovpn_getclient`. Whenever you need to mint or revoke a client certificate, temporarily restore `ca.key` to `data/pki/private/ca.key`, run `ovpn_getclient` or `ovpn_revokeclient`, and remove `ca.key` from the server again (or run `openvpn-admin` on a separate offline machine and copy the updated `crl.pem` back to the server).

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

Version updates are tracked in two parts:

* **Alpine base image & GitHub Actions (Dependabot):** Because [Dockerfile](Dockerfile) pins the Alpine base image by version and SHA256 digest, [`.github/dependabot.yml`](.github/dependabot.yml) runs weekly (Sundays) to open PRs for new Alpine releases (and GitHub Action updates).
* **Alpine APK packages (`check-for-updates.sh`):** The weekly [Check for Updates](.github/workflows/check-for-updates.yml) workflow—or running `./check-for-updates.sh` locally—rebuilds with `--no-cache` to pull the latest OpenVPN, OpenSSL, EasyRSA, and Python packages from the pinned Alpine branch and updates [`versions.txt`](versions.txt). That version info is merged into the release notes and title when releases are created.

*Note:* Dependabot PRs that bump the Alpine base image in `Dockerfile` do not update `versions.txt`. After merging a Dependabot Alpine update, run `./check-for-updates.sh` locally (or trigger the `Check for Updates` workflow manually) before tagging a release so `versions.txt` reflects the new Alpine version.

```bash
./check-for-updates.sh
```

## Releases

Releases are tagged with the current year, month, and an incrementing release number.

1. Tag release on `main` branch: `git tag <YYYY-MM-NUM> && git push --tags`

This will build and publish the latest Docker container tagged with that version and release it.
Image will be tagged as: `docker pull ghcr.io/tfasz/openvpn:<TAG>`
