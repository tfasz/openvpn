# pylint: disable=import-error,missing-function-docstring,missing-module-docstring
import os.path
import pytest
from client_config import ClientConfig
from ovpn_util import load_config, ValidationException
from pki_config import PkiConfig
from server_config import ServerConfig
from tests import PKI_BIN_DIR

def test_get_client_config(pki_config):
    client = ClientConfig(pki_config.vpn_dir, PKI_BIN_DIR)
    data = client.get("test")
    assert os.path.exists(os.path.join(pki_config.pki_dir, "private/test.key"))

    config = load_config(pki_config.vpn_dir, "config.json")
    assert data["common_name"] == config["common_name"]
    assert data["port"] == config["port"]
    assert data["proto"] == config["proto"]
    assert data["dns_servers"] == config["dns_servers"]
    assert data["slack_notify_url"] == config["slack_notify_url"]
    assert data["mtu"] == config["mtu"]
    assert data["enforcePQC"] == config["enforcePQC"]

def test_get_client_no_pki(pki_config):
    client_config = ClientConfig(pki_config.vpn_dir, PKI_BIN_DIR)
    client_config.pki_config.pki_dir = "/tmp/invalid-dir"
    with pytest.raises(ValidationException):
        client_config.get("test")

def test_revoke_client_config_fake_user(pki_config):
    """Ensure revoking a fake user throws exception."""
    client_config = ClientConfig(pki_config.vpn_dir, PKI_BIN_DIR)
    with pytest.raises(ValidationException):
        client_config.revoke("fake-user")

def test_revoke_client_config(pki_config):
    # Create client
    client = ClientConfig(pki_config.vpn_dir, PKI_BIN_DIR)
    client.get("test")
    assert os.path.exists(os.path.join(pki_config.pki_dir, "issued/test.crt"))
    # Revoke client and confirm the issued cert is removed. Note that as of
    # EasyRSA 3.2.3 the client key does remain in "private/test.key".
    client.revoke("test")
    assert not os.path.exists(os.path.join(pki_config.pki_dir, "issued/test.crt"))

def test_get_existing_client_with_offline_ca(pki_config):
    """Existing clients can still be re-exported after ca.key is moved offline."""
    client = ClientConfig(pki_config.vpn_dir, PKI_BIN_DIR)
    data1 = client.get("test")
    data2 = client.get("test2")
    assert "BEGIN OpenVPN tls-crypt-v2 client key" in data1["tls_crypt_key"]
    assert data1["tls_crypt_key"] != data2["tls_crypt_key"]

    os.remove(pki_config.ca_key_file)
    data = client.get("test")
    assert "BEGIN CERTIFICATE" in data["client_cert"]

    # Removing the per-client tls-crypt-v2 key simulates migrating an existing cert to tls-crypt-v2
    os.remove(pki_config.get_client_tls_crypt_v2_key("test"))
    migrated = client.get("test")
    assert "BEGIN OpenVPN tls-crypt-v2 client key" in migrated["tls_crypt_key"]

def test_get_client_legacy_tls_crypt(get_temp_dir):
    """Verify legacy shared tls-crypt still works when tlsCryptV2 is disabled."""
    legacy_server = ServerConfig(get_temp_dir, "vpn.example.com", 1194, True, ["192.168.0.2"], tls_crypt_v2=False)
    legacy_server.save()
    pki = PkiConfig(get_temp_dir, PKI_BIN_DIR)
    pki.init()
    client = ClientConfig(get_temp_dir, PKI_BIN_DIR)
    data = client.get("legacy-user")
    assert "BEGIN OpenVPN Static key V1" in data["tls_crypt_key"]
