#!/usr/bin/env python3
# pylint: disable=no-value-for-parameter
"""CLI to revoke the ovpn cert for a user."""
import sys
import click
from client_config import ClientConfig
from ovpn_util import get_ca_passphrase, ValidationException

@click.command()
@click.argument("name")
@click.option("-D", "--vpndir", envvar='OPENVPN', help="OpenVPN config directory")
@click.option("-b", "--bindir", envvar='EASYRSA', help="PKI binary directory")
def revoke_client(name, vpndir, bindir):
    """Revoke the ovpn cert file for a user."""
    try:
        client_config = ClientConfig(vpndir, bindir)
        ca_passphrase = None
        if client_config.client_exists(name) and client_config.pki_config.is_ca_key_encrypted():
            ca_passphrase = get_ca_passphrase()
        client_config.revoke(name, ca_passphrase=ca_passphrase)
    except ValidationException as ex:
        click.echo(ex, err=True)
        sys.exit(1)

if __name__ == '__main__':
    revoke_client()
