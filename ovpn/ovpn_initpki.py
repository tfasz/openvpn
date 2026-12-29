#!/usr/bin/env python3
# pylint: disable=no-value-for-parameter
"""CLI command for initializing the PKI config of the VPN server"""
import sys
import click
from pki_config import PkiConfig
from ovpn_util import get_ca_passphrase, load_config, ValidationException

@click.command()
@click.option("-D", "--vpndir", envvar='OPENVPN', help="OpenVPN config directory")
@click.option("-b", "--bindir", envvar='EASYRSA', help="PKI binary directory")
@click.option("--passphrase", is_flag=True, help="Encrypt the CA private key with a passphrase")
def gen_pki(vpndir, bindir, passphrase):
    """Generate VPN PKI"""
    try:
        # Validate config exists before prompting for a CA passphrase.
        load_config(vpndir)
        ca_passphrase = get_ca_passphrase(confirm=True) if passphrase else None
        pki_config = PkiConfig(vpndir, bindir)
        pki_config.init(ca_passphrase=ca_passphrase)
    except ValidationException as ex:
        click.echo(ex, err=True)
        sys.exit(1)

if __name__ == '__main__':
    gen_pki()
