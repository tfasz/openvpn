# pylint: disable=import-error,missing-function-docstring,missing-module-docstring
import os.path
from click.testing import CliRunner
from ovpn_initpki import gen_pki
from pki_config import PkiConfig
from tests import PKI_BIN_DIR

def test_pki_cli(server_config):
    result = CliRunner().invoke(gen_pki, ["-D", server_config.vpn_dir, "-b", PKI_BIN_DIR])
    pki_dir = os.path.join(server_config.vpn_dir, "pki")
    assert result.exit_code == 0
    assert os.path.exists(os.path.join(pki_dir, "ca.crt"))
    assert os.path.exists(os.path.join(pki_dir, "crl.pem"))
    assert os.path.exists(os.path.join(pki_dir, "private/ca.key"))
    assert os.path.exists(os.path.join(pki_dir, "private/vpn.example.com.key"))
    assert os.path.exists(os.path.join(pki_dir, "tls-crypt-v2-server.key"))
    assert PkiConfig(server_config.vpn_dir, PKI_BIN_DIR).is_ca_key_encrypted() is False

def test_pki_cli_passphrase_prompt(server_config, monkeypatch):
    monkeypatch.delenv("OVPN_CA_PASSPHRASE", raising=False)
    result = CliRunner().invoke(
        gen_pki,
        ["-D", server_config.vpn_dir, "-b", PKI_BIN_DIR, "--passphrase"],
        input="test-ca-passphrase\ntest-ca-passphrase\n",
    )
    assert result.exit_code == 0
    assert PkiConfig(server_config.vpn_dir, PKI_BIN_DIR).is_ca_key_encrypted() is True

def test_pki_cli_passphrase_env(server_config, monkeypatch):
    monkeypatch.setenv("OVPN_CA_PASSPHRASE", "test-ca-passphrase")
    result = CliRunner().invoke(gen_pki, ["-D", server_config.vpn_dir, "-b", PKI_BIN_DIR, "--passphrase"])
    assert result.exit_code == 0
    assert PkiConfig(server_config.vpn_dir, PKI_BIN_DIR).is_ca_key_encrypted() is True

def test_pki_cli_short_passphrase(server_config, monkeypatch):
    monkeypatch.setenv("OVPN_CA_PASSPHRASE", "short")
    result = CliRunner().invoke(gen_pki, ["-D", server_config.vpn_dir, "-b", PKI_BIN_DIR, "--passphrase"])
    assert result.exit_code == 1

# Test with no valid config present
def test_pki_cli_no_config(server_config):
    invalid_config_dir = os.path.join(server_config.vpn_dir, "invalid_dir")
    result = CliRunner().invoke(gen_pki, ["-D", invalid_config_dir, "-b", PKI_BIN_DIR])
    assert result.exit_code == 1
