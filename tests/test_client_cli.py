# pylint: disable=import-error,missing-function-docstring,missing-module-docstring
import os
from click.testing import CliRunner
from ovpn_getclient import get_client
from ovpn_revokeclient import revoke_client
from pki_config import PkiConfig
from tests import PKI_BIN_DIR

def test_client_cli(pki_config):
    result = CliRunner().invoke(get_client, args=["-D", pki_config.vpn_dir, "-b", PKI_BIN_DIR, "test"])
    assert result.exit_code == 0

def test_client_cli_no_pki():
    result = CliRunner().invoke(get_client, ["-D", "/tmp/invalid-dir", "-b", PKI_BIN_DIR, "test"])
    assert result.exit_code == 1

def test_revoke_client_cli_no_user(pki_config):
    result = CliRunner().invoke(revoke_client, ["-D", pki_config.vpn_dir, "-b", PKI_BIN_DIR, "fake-user"])
    assert result.exit_code == 1

def test_revoke_client_cli_no_pki():
    result = CliRunner().invoke(revoke_client, ["-D", "/tmp/invalid-dir", "-b", PKI_BIN_DIR, "test"])
    assert result.exit_code == 1

def test_client_cli_encrypted_ca(server_config, monkeypatch):
    """Verify interactive CA passphrase prompt on getclient and revokeclient without polluting stdout."""
    monkeypatch.delenv("OVPN_CA_PASSPHRASE", raising=False)
    pki = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    pki.init(ca_passphrase="test-ca-passphrase")

    # Generating a new client prompts on stderr and outputs clean .ovpn on stdout
    result = CliRunner().invoke(
        get_client,
        ["-D", server_config.vpn_dir, "-b", PKI_BIN_DIR, "alice"],
        input="test-ca-passphrase\n",
    )
    assert result.exit_code == 0
    assert "BEGIN CERTIFICATE" in result.stdout

    # Re-exporting an existing client does not prompt or require a passphrase
    result_existing = CliRunner().invoke(
        get_client,
        ["-D", server_config.vpn_dir, "-b", PKI_BIN_DIR, "alice"],
    )
    assert result_existing.exit_code == 0
    assert "BEGIN CERTIFICATE" in result_existing.stdout

    # Wrong passphrase fails cleanly on revoke
    result_bad_revoke = CliRunner().invoke(
        revoke_client,
        ["-D", server_config.vpn_dir, "-b", PKI_BIN_DIR, "alice"],
        input="wrong-passphrase\n",
    )
    assert result_bad_revoke.exit_code == 1
    assert os.path.exists(os.path.join(pki.pki_dir, "issued/alice.crt"))

    # Valid passphrase revokes cleanly
    result_revoke = CliRunner().invoke(
        revoke_client,
        ["-D", server_config.vpn_dir, "-b", PKI_BIN_DIR, "alice"],
        input="test-ca-passphrase\n",
    )
    assert result_revoke.exit_code == 0
    assert not os.path.exists(os.path.join(pki.pki_dir, "issued/alice.crt"))
