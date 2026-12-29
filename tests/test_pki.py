# pylint: disable=import-error,missing-function-docstring,missing-module-docstring
import os
import subprocess
import pytest
from pki_config import PkiConfig
from server_config import ServerConfig
from ovpn_util import read_file, read_crl_next_update_date, read_x509_end_date, write_file, ValidationException
from tests import PKI_BIN_DIR, assert_between, day_diff_now, read_expected_output

TEST_CA_PASSPHRASE = "test-ca-passphrase"
VERIFY_SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../ovpn/ovpn_tlscrypt_verify"))

def test_pki_error(server_config):
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    config.pki_dir = "/tmp/invalid-dir"
    with pytest.raises(Exception):
        config.exec_pki("invalid-argument")

def test_pki_config(server_config):
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    config.init()
    assert config.is_ca_key_present() is True
    assert config.is_ca_key_encrypted() is False
    assert read_file(os.path.join(config.pki_dir, "vars")) == read_expected_output("vars")
    assert read_file(os.path.join(server_config.vpn_dir, "crl.pem")) == read_file(os.path.join(config.pki_dir, "crl.pem"))
    assert (os.stat(os.path.join(server_config.vpn_dir, "crl.pem")).st_mode & 0o777) == 0o640
    assert (os.stat(config.tls_crypt_v2_server_key).st_mode & 0o777) == 0o600
    assert "BEGIN OpenVPN tls-crypt-v2 server key" in read_file(config.tls_crypt_v2_server_key)
    assert (os.stat(os.path.join(server_config.vpn_dir, "tls-crypt-v2-revoked")).st_mode & 0o777) == 0o640
    assert_between(day_diff_now(read_x509_end_date(os.path.join(config.pki_dir, "ca.crt"))), 3648, 3652)
    assert_between(day_diff_now(read_x509_end_date(os.path.join(config.pki_dir, "issued/vpn.example.com.crt"))), 3648, 3652)
    assert_between(day_diff_now(read_crl_next_update_date(os.path.join(config.pki_dir, "crl.pem"))), 3648, 3652)

def test_pki_config_legacy_tls_crypt(get_temp_dir):
    """Verify legacy tls-crypt key is generated when tlsCryptV2 is disabled."""
    legacy_server = ServerConfig(get_temp_dir, "vpn.example.com", 1194, True, ["192.168.0.2"], tls_crypt_v2=False)
    legacy_server.save()
    config = PkiConfig(get_temp_dir, PKI_BIN_DIR)
    config.init()
    assert (os.stat(config.tls_crypt_key).st_mode & 0o777) == 0o600
    assert not os.path.exists(config.tls_crypt_v2_server_key)

def test_pki_config_client(server_config):
    """Verify we can generate a client config with per-client tls-crypt-v2 key."""
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    config.init()
    config.gen_client("test")
    assert os.path.exists(os.path.join(config.pki_dir, "issued/test.crt"))
    assert os.path.exists(os.path.join(config.pki_dir, "private/test.key"))
    client_tc_key = config.get_client_tls_crypt_v2_key("test")
    assert (os.stat(client_tc_key).st_mode & 0o777) == 0o600
    assert "BEGIN OpenVPN tls-crypt-v2 client key" in read_file(client_tc_key)
    assert_between(day_diff_now(read_x509_end_date(os.path.join(config.pki_dir, "issued/test.crt"))), 3648, 3652)

def test_pki_tls_crypt_v2_verify_and_revoke(server_config):
    """Verify ovpn_tlscrypt_verify allows active clients and blocks revoked ones before TLS."""
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    config.init()
    config.gen_client("alice")
    config.gen_client("alice2")

    meta_file = os.path.join(server_config.vpn_dir, "meta.tmp")
    write_file(meta_file, "alice")
    env = {"OPENVPN": server_config.vpn_dir, "metadata_type": "0", "metadata_file": meta_file}

    # Active client passes verification
    assert subprocess.run([VERIFY_SCRIPT], env=env, check=False).returncode == 0

    # Wrong metadata_type (e.g. timestamp-only type 1) is rejected
    assert subprocess.run([VERIFY_SCRIPT], env={**env, "metadata_type": "1"}, check=False).returncode != 0

    # Revoking alice removes her tls-crypt-v2 key and blocks her in ovpn_tlscrypt_verify
    config.revoke_client("alice")
    assert not os.path.exists(config.get_client_tls_crypt_v2_key("alice"))
    assert subprocess.run([VERIFY_SCRIPT], env=env, check=False).returncode != 0

    # Exact-line match ensures revoking alice does not block alice2
    write_file(meta_file, "alice2")
    assert subprocess.run([VERIFY_SCRIPT], env=env, check=False).returncode == 0

    # Re-minting a key clears the revoked entry and errors clearly if server key is missing
    config.gen_client_tls_crypt_v2_key("alice")
    write_file(meta_file, "alice")
    assert subprocess.run([VERIFY_SCRIPT], env=env, check=False).returncode == 0

    os.remove(config.tls_crypt_v2_server_key)
    with pytest.raises(ValidationException):
        config.gen_client_tls_crypt_v2_key("bob")

def test_pki_encrypted_ca(server_config, monkeypatch):
    """Verify encrypted CA init, client signing, revocation, and passphrase validation."""
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)

    # Reject empty or too-short passphrase when passphrase encryption is requested
    with pytest.raises(ValidationException):
        config.init(ca_passphrase="")
    with pytest.raises(ValidationException):
        config.init(ca_passphrase="short")

    config.init(ca_passphrase=TEST_CA_PASSPHRASE)
    assert config.is_ca_key_encrypted() is True
    assert os.path.exists(os.path.join(config.pki_dir, "issued/vpn.example.com.crt"))
    assert os.path.exists(os.path.join(server_config.vpn_dir, "crl.pem"))

    # Missing passphrase raises ValidationException
    monkeypatch.delenv("OVPN_CA_PASSPHRASE", raising=False)
    with pytest.raises(ValidationException):
        config.gen_client("alice")

    # Wrong passphrase fails BEFORE creating an orphaned client key
    with pytest.raises(ValidationException):
        config.gen_client("alice", ca_passphrase="wrong-passphrase")
    assert not os.path.exists(os.path.join(config.pki_dir, "private/alice.key"))

    # Correct passphrase (including via OVPN_CA_PASSPHRASE env var) signs and revokes cleanly
    monkeypatch.setenv("OVPN_CA_PASSPHRASE", TEST_CA_PASSPHRASE)
    config.gen_client("alice")
    assert os.path.exists(os.path.join(config.pki_dir, "issued/alice.crt"))
    config.revoke_client("alice")
    assert not os.path.exists(os.path.join(config.pki_dir, "issued/alice.crt"))

def test_pki_offline_ca_missing_key(server_config):
    """Verify clear error when ca.key has been moved offline."""
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    config.init()
    os.remove(config.ca_key_file)
    assert config.is_ca_key_present() is False
    assert config.is_ca_key_encrypted() is False
    with pytest.raises(ValidationException):
        config.gen_client("alice")

def test_pki_gen_crl_legacy_nogroup(server_config):
    """Ensure gen_crl keeps 0644 if server.conf still uses legacy 'group nogroup'."""
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    config.init()
    server_conf_path = os.path.join(server_config.vpn_dir, "server.conf")
    crl_path = os.path.join(server_config.vpn_dir, "crl.pem")

    write_file(server_conf_path, read_file(server_conf_path).replace("group openvpn", "group nogroup"))
    config.gen_crl()
    assert (os.stat(crl_path).st_mode & 0o777) == 0o644

    # Without server.conf present, default to restricted 0640 permissions
    os.remove(server_conf_path)
    config.gen_crl()
    assert (os.stat(crl_path).st_mode & 0o777) == 0o640
