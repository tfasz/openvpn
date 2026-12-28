# pylint: disable=import-error,missing-function-docstring,missing-module-docstring
import os
import pytest
from pki_config import PkiConfig
from ovpn_util import read_file, read_crl_next_update_date, read_x509_end_date, write_file
from tests import PKI_BIN_DIR, assert_between, day_diff_now, read_expected_output

def test_pki_error(server_config):
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    config.pki_dir = "/tmp/invalid-dir"
    with pytest.raises(Exception):
        config.exec_pki("invalid-argument")

def test_pki_config(server_config):
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    config.init()
    assert read_file(os.path.join(config.pki_dir, "vars")) == read_expected_output("vars")
    assert read_file(os.path.join(server_config.vpn_dir, "crl.pem")) == read_file(os.path.join(config.pki_dir, "crl.pem"))
    assert (os.stat(os.path.join(server_config.vpn_dir, "crl.pem")).st_mode & 0o777) == 0o640
    assert (os.stat(config.tls_crypt_key).st_mode & 0o777) == 0o600
    assert_between(day_diff_now(read_x509_end_date(os.path.join(config.pki_dir, "ca.crt"))), 3648, 3652)
    assert_between(day_diff_now(read_x509_end_date(os.path.join(config.pki_dir, "issued/vpn.example.com.crt"))), 3648, 3652)
    assert_between(day_diff_now(read_crl_next_update_date(os.path.join(config.pki_dir, "crl.pem"))), 3648, 3652)

def test_pki_config_client(server_config):
    """Verify we can generate a client config."""
    config = PkiConfig(server_config.vpn_dir, PKI_BIN_DIR)
    config.init()
    config.gen_client("test")
    assert os.path.exists(os.path.join(config.pki_dir, "issued/test.crt"))
    assert os.path.exists(os.path.join(config.pki_dir, "private/test.key"))
    assert_between(day_diff_now(read_x509_end_date(os.path.join(config.pki_dir, "issued/test.crt"))), 3648, 3652)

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
