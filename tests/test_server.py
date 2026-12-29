# pylint: disable=import-error,missing-function-docstring,missing-module-docstring
from server_config import ServerConfig
from ovpn_util import load_config, load_json
from tests import get_expected_output_file, read_expected_output

def test_server_config(get_temp_dir):
    # Generate the JSON data and validate
    config = ServerConfig(get_temp_dir, "vpn.example.com", 1194, True, ["192.168.0.2","192.168.0.3"])
    assert config.data["enforcePQC"] is True
    assert config.data["tlsCryptV2"] is True
    assert config.render() == load_json(get_expected_output_file("test-server-conf.json"))

def test_server_config_mtu(get_temp_dir):
    config = ServerConfig(get_temp_dir, "vpn.example.com", 1194, True, ["192.168.0.2","192.168.0.3"], mtu=1400)
    assert "tun-mtu 1400" in config.render()

def test_server_config_no_pqc(get_temp_dir):
    config = ServerConfig(get_temp_dir, "vpn.example.com", 1194, True, ["192.168.0.2","192.168.0.3"], enforce_pqc=False)
    assert config.data["enforcePQC"] is False
    assert config.render() == read_expected_output("test-server-no-pqc.conf")

def test_server_config_no_tls_crypt_v2(get_temp_dir):
    config = ServerConfig(get_temp_dir, "vpn.example.com", 1194, True, ["192.168.0.2","192.168.0.3"], tls_crypt_v2=False)
    assert config.data["tlsCryptV2"] is False
    assert config.render() == read_expected_output("test-server-no-tls-crypt-v2.conf")

def test_server_config_save_enforce_pqc(get_temp_dir):
    config = ServerConfig(get_temp_dir, "vpn.example.com", 1194, True, ["192.168.0.2","192.168.0.3"])
    config.save()
    saved = load_config(get_temp_dir)
    assert saved["enforcePQC"] is True
    assert saved["tlsCryptV2"] is True

    config_no_pqc = ServerConfig(
        get_temp_dir, "vpn.example.com", 1194, True, ["192.168.0.2","192.168.0.3"],
        enforce_pqc=False, tls_crypt_v2=False,
    )
    config_no_pqc.save()
    saved_no_pqc = load_config(get_temp_dir)
    assert saved_no_pqc["enforcePQC"] is False
    assert saved_no_pqc["tlsCryptV2"] is False
