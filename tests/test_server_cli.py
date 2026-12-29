# pylint: disable=import-error,missing-function-docstring,missing-module-docstring
import os

from click.testing import CliRunner
from ovpn_genconfig import gen_server
from ovpn_util import load_config, read_file
from tests import read_expected_output

def test_server_cli(get_temp_dir):
    result = CliRunner().invoke(gen_server, ["-t", "-d", "192.168.0.2", "-d", "192.168.0.3", "-D", get_temp_dir, "vpn.example.com"])
    print(f"{result.output}")
    assert result.exit_code == 0
    assert read_file(os.path.join(get_temp_dir, "server.conf")) == read_expected_output("test-server.conf")
    assert load_config(get_temp_dir)["enforcePQC"] is True

def test_server_cli_no_pqc(get_temp_dir):
    result = CliRunner().invoke(gen_server, ["-t", "-d", "192.168.0.2", "-d", "192.168.0.3", "-D", get_temp_dir,
                                             "--no-enforce-pqc", "vpn.example.com"])
    print(f"{result.output}")
    assert result.exit_code == 0
    assert read_file(os.path.join(get_temp_dir, "server.conf")) == read_expected_output("test-server-no-pqc.conf")
    assert load_config(get_temp_dir)["enforcePQC"] is False

def test_server_cli_no_tls_crypt_v2(get_temp_dir):
    result = CliRunner().invoke(gen_server, ["-t", "-d", "192.168.0.2", "-d", "192.168.0.3", "-D", get_temp_dir,
                                             "--no-tls-crypt-v2", "vpn.example.com"])
    print(f"{result.output}")
    assert result.exit_code == 0
    assert read_file(os.path.join(get_temp_dir, "server.conf")) == read_expected_output("test-server-no-tls-crypt-v2.conf")
    assert load_config(get_temp_dir)["tlsCryptV2"] is False

def test_server_cli_slack(get_temp_dir):
    result = CliRunner().invoke(gen_server, ["-t", "-d", "192.168.0.2", "-d", "192.168.0.3", "-D", get_temp_dir,
                                             "-s", "https://hooks.slack.com/foo", "vpn.example.com"])
    print(f"{result.output}")
    assert result.exit_code == 0
    assert read_file(os.path.join(get_temp_dir, "server.conf")) == read_expected_output("test-server-slack.conf")

def test_server_cli_http_notify(get_temp_dir):
    result = CliRunner().invoke(gen_server, ["-t", "-d", "192.168.0.2", "-d", "192.168.0.3", "-D", get_temp_dir,
                                             "-n", "https://ntfy.example.com/openvpn", "-H", "Tags: lock",
                                             "vpn.example.com"])
    print(f"{result.output}")
    assert result.exit_code == 0
    assert read_file(os.path.join(get_temp_dir, "server.conf")) == read_expected_output("test-server-slack.conf")
    saved = load_config(get_temp_dir)
    assert saved["notify_url"] == "https://ntfy.example.com/openvpn"
    assert saved["notify_headers"] == ["Tags: lock"]
