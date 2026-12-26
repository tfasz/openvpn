# pylint: disable=import-error,missing-function-docstring,missing-module-docstring,missing-class-docstring
import json
import subprocess
import urllib.error
from unittest.mock import patch
from click.testing import CliRunner
from ovpn_notify import notify
from server_config import ServerConfig
from tests import MockHttpResponse

def _create_notify_config(vpn_dir, slack_notify_url=None, notify_url=None, notify_headers=None):
    config = ServerConfig(
        vpn_dir,
        "vpn.example.com",
        1194,
        True,
        ["192.168.0.2", "192.168.0.3"],
        slack_notify_url=slack_notify_url,
        notify_url=notify_url,
        notify_headers=notify_headers,
    )
    config.save()
    return config

def test_notify_cli(get_temp_dir):
    config = _create_notify_config(get_temp_dir, slack_notify_url="https://hooks.slack.com/services/test")
    with patch("urllib.request.urlopen", return_value=MockHttpResponse(200, "Ok")) as mock_urlopen:
        result = CliRunner().invoke(notify, ["--sync", "-D", config.vpn_dir, "-e", "client-connect", "-c", "test"])
        print(f"{result.output}")
        assert result.exit_code == 0
        assert result.output == "Slack notification status #200:Ok\n"
        req = mock_urlopen.call_args[0][0]
        assert req.full_url == "https://hooks.slack.com/services/test"
        assert req.get_method() == "POST"
        assert json.loads(req.data.decode("utf-8")) == {"text": "User test connected @ None from None"}

def test_notify_cli_disconnect(get_temp_dir):
    config = _create_notify_config(get_temp_dir, slack_notify_url="https://hooks.slack.com/services/test")
    with patch("urllib.request.urlopen", return_value=MockHttpResponse(200, "Ok")) as mock_urlopen:
        result = CliRunner().invoke(notify, ["--sync", "-D", config.vpn_dir, "-e", "client-disconnect", "-c", "test", "-d", "60",
                                             "-s", "100", "-r", "200"])
        print(f"{result.output}")
        assert result.exit_code == 0
        assert result.output == "Slack notification status #200:Ok\n"
        req = mock_urlopen.call_args[0][0]
        assert json.loads(req.data.decode("utf-8")) == {
            "text": "User test disconnected after 60s, sent: 100, received: 200"
        }

def test_notify_cli_http_ntfy(get_temp_dir):
    config = _create_notify_config(
        get_temp_dir,
        notify_url="https://ntfy.example.com/openvpn",
        notify_headers=["Tags: lock"],
    )
    with patch("urllib.request.urlopen", return_value=MockHttpResponse(200, "Ok")) as mock_urlopen:
        result = CliRunner().invoke(notify, ["--sync", "-D", config.vpn_dir, "-e", "client-connect", "-c", "test", "-i", "1.2.3.4"])
        assert result.exit_code == 0
        assert result.output == "HTTP notification status #200:Ok\n"
        req = mock_urlopen.call_args[0][0]
        assert req.full_url == "https://ntfy.example.com/openvpn"
        assert req.get_header("Title") == "OpenVPN Connect"
        assert req.get_header("Tags") == "lock"
        assert req.data == b"User test connected @ None from 1.2.3.4"

def test_notify_cli_no_slack(server_config):
    with patch("urllib.request.urlopen") as mock_urlopen:
        result = CliRunner().invoke(notify, ["--sync", "-D", server_config.vpn_dir, "-e", "client-connect", "-c", "test"])
        assert result.exit_code == 0
        assert result.output == ""
        mock_urlopen.assert_not_called()

def test_notify_cli_fail_open_on_http_error(get_temp_dir):
    config = _create_notify_config(get_temp_dir, slack_notify_url="https://hooks.slack.com/services/test")
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
        result = CliRunner().invoke(notify, ["--sync", "-D", config.vpn_dir, "-e", "client-connect", "-c", "test"])
        assert result.exit_code == 0
        assert "Slack notification failed" in result.output

def test_notify_cli_fail_open_missing_config():
    result = CliRunner().invoke(notify, ["--sync", "-D", "/tmp/nonexistent-ovpn-dir", "-e", "client-connect", "-c", "test"])
    assert result.exit_code == 0
    assert "Notification error (ignored)" in result.output

def test_notify_cli_async_default(server_config):
    with patch("subprocess.Popen") as mock_popen:
        result = CliRunner().invoke(notify, ["-D", server_config.vpn_dir, "-e", "client-connect", "-c", "test", "-i", "1.2.3.4"])
        assert result.exit_code == 0
        mock_popen.assert_called_once()
        cmd = mock_popen.call_args[0][0]
        kwargs = mock_popen.call_args[1]
        assert "--sync" in cmd
        assert "-D" in cmd and server_config.vpn_dir in cmd
        assert "-c" in cmd and "test" in cmd
        assert kwargs["start_new_session"] is True
        assert kwargs["stdin"] == subprocess.DEVNULL

def test_notify_cli_async_empty_sys_executable(server_config):
    with patch("ovpn_notify.sys.executable", ""), patch("subprocess.Popen") as mock_popen:
        result = CliRunner().invoke(notify, ["-D", server_config.vpn_dir, "-e", "client-connect", "-c", "test"])
        assert result.exit_code == 0
        cmd = mock_popen.call_args[0][0]
        assert cmd[0] == "/usr/bin/python3"

def test_notify_cli_async_fail_open(server_config):
    with patch("subprocess.Popen", side_effect=OSError("spawn failed")):
        result = CliRunner().invoke(notify, ["-D", server_config.vpn_dir, "-e", "client-connect", "-c", "test"])
        assert result.exit_code == 0
        assert "Notification error (ignored)" in result.output
