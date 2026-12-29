#!/usr/bin/env python3
# pylint: disable=no-value-for-parameter
"""CLI to generate the VPN server config file from args."""
import click
from server_config import ServerConfig

@click.command()
@click.argument("name")
@click.option("-p", "--port", type=int, default=1194, help="Network port VPN will listen for traffic", metavar="<PORT>")
@click.option("-t", "--tcp", is_flag=True, help="Enable TCP instead of UDP protocol")
@click.option("-d", "--dns", multiple=True, help="Add dns server to the list", metavar="<IP>")
@click.option("-D", "--vpndir", envvar='OPENVPN', help="OpenVPN config directory", metavar="<DIR>")
@click.option("-s", "--slack-notify", help="Slack webhook URL to notify on connect/disconnect events", metavar="<URL>")
@click.option("-n", "--notify-url",
              help="Generic HTTP URL (e.g. ntfy) to POST notifications on connect/disconnect events",
              metavar="<URL>")
@click.option("-H", "--notify-header", multiple=True,
              help="Custom HTTP header (Key: Value) for --notify-url; may be specified multiple times",
              metavar="<HEADER>")
@click.option("-m", "--mtu", type=int, default=1500, help="MTU size for VPN tunnel", metavar="<MTU>")
@click.option("--enforce-pqc/--no-enforce-pqc", default=True,
              help="Enforce post-quantum cryptography algorithms (default: enabled)")
@click.option("--tls-crypt-v2/--no-tls-crypt-v2", default=True,
              help="Use per-client tls-crypt-v2 control channel keys (default: enabled)")
def gen_server(vpndir, name, port, tcp, dns, slack_notify, notify_url, notify_header, mtu, enforce_pqc, tls_crypt_v2):
    """Generate VPN server config for NAME"""
    server_config = ServerConfig(
        vpndir, name, port, tcp, dns, slack_notify, mtu, enforce_pqc,
        notify_url=notify_url, notify_headers=notify_header, tls_crypt_v2=tls_crypt_v2,
    )
    server_config.save()

if __name__ == '__main__':
    gen_server()
