# pylint: disable=import-error,missing-function-docstring,missing-module-docstring,missing-class-docstring
import json
from unittest.mock import patch
from click.testing import CliRunner
from ovpn_notify import notify
from server_config import ServerConfig

class MockResponse:
    def __init__(self, status, body):
        self.status = status
        self._body = body.encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

def _create_slack_config(vpn_dir):
    config = ServerConfig(
        vpn_dir,
        "vpn.example.com",
        1194,
        True,
        ["192.168.0.2", "192.168.0.3"],
        slack_notify_url="https://hooks.slack.com/services/test",
    )
    config.save()
    return config

def test_notify_cli(get_temp_dir):
    config = _create_slack_config(get_temp_dir)
    with patch("urllib.request.urlopen", return_value=MockResponse(200, "Ok")) as mock_urlopen:
        result = CliRunner().invoke(notify, ["-D", config.vpn_dir, "-e", "client-connect", "-c", "test"])
        print(f"{result.output}")
        assert result.exit_code == 0
        assert result.output == "Slack notification status #200:Ok\n"
        req = mock_urlopen.call_args[0][0]
        assert req.full_url == "https://hooks.slack.com/services/test"
        assert req.get_method() == "POST"
        assert json.loads(req.data.decode("utf-8")) == {"text": "User test connected @ None from None"}

def test_notify_cli_disconnect(get_temp_dir):
    config = _create_slack_config(get_temp_dir)
    with patch("urllib.request.urlopen", return_value=MockResponse(200, "Ok")) as mock_urlopen:
        result = CliRunner().invoke(notify, ["-D", config.vpn_dir, "-e", "client-disconnect", "-c", "test", "-d", "60",
                                             "-s", "100", "-r", "200"])
        print(f"{result.output}")
        assert result.exit_code == 0
        assert result.output == "Slack notification status #200:Ok\n"
        req = mock_urlopen.call_args[0][0]
        assert json.loads(req.data.decode("utf-8")) == {
            "text": "User test disconnected after 60s, sent: 100, received: 200"
        }

def test_notify_cli_no_slack(server_config):
    with patch("urllib.request.urlopen") as mock_urlopen:
        result = CliRunner().invoke(notify, ["-D", server_config.vpn_dir, "-e", "client-connect", "-c", "test"])
        assert result.exit_code == 0
        assert result.output == ""
        mock_urlopen.assert_not_called()
