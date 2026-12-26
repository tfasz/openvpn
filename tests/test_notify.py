# pylint: disable=import-error,missing-function-docstring,missing-module-docstring,missing-class-docstring
import urllib.error
from unittest.mock import patch
import pytest
from notify_handler import (
    get_duration_text,
    HttpNotification,
    NotificationHandler,
    parse_headers,
    SlackNotification,
    validate_http_url,
)
from server_config import ServerConfig
from tests import MockHttpResponse

class MockHandler():
    def __init__(self):
        self.msg = None

    def send(self, msg):
        self.msg = msg

def test_get_duration_text_seconds():
    assert get_duration_text(55) == "55s"
    assert get_duration_text(90) == "90s"

def test_get_duration_text_minutes():
    assert get_duration_text(120) == "2m"
    assert get_duration_text(240) == "4m"
    assert get_duration_text(3600) == "60m"

def test_get_duration_text_hours():
    assert get_duration_text(7200) == "2h"
    assert get_duration_text(7201) == "2h"
    assert get_duration_text(14400) == "4h"
    assert get_duration_text(129600) == "36h"

def test_validate_http_url():
    validate_http_url("https://ntfy.example.com/openvpn")
    validate_http_url("http://127.0.0.1:8080/topic")
    with pytest.raises(ValueError):
        validate_http_url("file:///etc/passwd")
    with pytest.raises(ValueError):
        validate_http_url("not-a-url")

def test_parse_headers():
    assert parse_headers(None) == {}
    assert parse_headers({"X-Foo": " bar "}) == {"X-Foo": "bar"}
    assert parse_headers(["Authorization: Bearer tok", "Tags: lock", "malformed", ":empty"]) == {
        "Authorization": "Bearer tok",
        "Tags": "lock",
    }

def test_handler_connect(server_config):
    mock = MockHandler()
    handler = NotificationHandler(server_config.vpn_dir, "client-connect", "2022-01-01 12:00:00", None, "1.1.1.1", "test", None, None)
    handler.set_handler(mock)
    handler.send()
    assert mock.msg == "User test connected @ 2022-01-01 12:00:00 from 1.1.1.1"

def test_handler_disconnect(server_config):
    mock = MockHandler()
    handler = NotificationHandler(server_config.vpn_dir, "client-disconnect", "2022-01-01 12:00:00", 120, "1.1.1.1", "test", 100, 200)
    handler.set_handler(mock)
    handler.send()
    assert mock.msg == "User test disconnected after 2m, sent: 100, received: 200"

def test_handler_unknown_event(server_config):
    mock = MockHandler()
    handler = NotificationHandler(server_config.vpn_dir, "unknown-event", "2022-01-01 12:00:00", 120, "1.1.1.1", "test", 100, 200)
    handler.set_handler(mock)
    handler.send()
    assert mock.msg is None

def test_slack_notification_fail_open():
    notifier = SlackNotification("https://hooks.slack.com/services/test")
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("timeout")):
        assert notifier.send("hello") is None

def test_slack_notification_invalid_url():
    notifier = SlackNotification("file:///etc/passwd")
    assert notifier.send("hello") is None

def test_http_notification_ntfy_and_env_token(monkeypatch):
    monkeypatch.setenv("OVPN_NOTIFY_TOKEN", "tk_secret")
    notifier = HttpNotification("https://ntfy.example.com/openvpn", headers=["Tags: lock"])
    with patch("urllib.request.urlopen", return_value=MockHttpResponse(200, "ok")) as mock_urlopen:
        assert notifier.send("User alice connected", title="OpenVPN Connect") == (200, "ok")
        req = mock_urlopen.call_args[0][0]
        assert req.full_url == "https://ntfy.example.com/openvpn"
        assert req.get_method() == "POST"
        assert req.data == b"User alice connected"
        assert req.get_header("Title") == "OpenVPN Connect"
        assert req.get_header("Tags") == "lock"
        assert req.get_header("Authorization") == "Bearer tk_secret"

def test_http_notification_explicit_auth_precedence(monkeypatch):
    monkeypatch.setenv("OVPN_NOTIFY_TOKEN", "tk_env")
    notifier = HttpNotification("https://ntfy.example.com/openvpn", headers=["Authorization: Bearer tk_explicit"])
    with patch("urllib.request.urlopen", return_value=MockHttpResponse(200, "ok")) as mock_urlopen:
        notifier.send("hello")
        req = mock_urlopen.call_args[0][0]
        assert req.get_header("Authorization") == "Bearer tk_explicit"

def test_http_notification_fail_open():
    notifier = HttpNotification("https://ntfy.example.com/openvpn")
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
        assert notifier.send("hello", title="OpenVPN Connect") is None

def test_handler_multiple_targets(get_temp_dir):
    config = ServerConfig(
        get_temp_dir,
        "vpn.example.com",
        1194,
        True,
        ["1.1.1.1"],
        slack_notify_url="https://hooks.slack.com/services/test",
        notify_url="https://ntfy.example.com/openvpn",
        notify_headers=["Priority: default"],
    )
    config.save()
    with patch("urllib.request.urlopen", return_value=MockHttpResponse(200, "ok")) as mock_urlopen:
        handler = NotificationHandler(get_temp_dir, "client-connect", "2022-01-01 12:00:00", None, "1.1.1.1", "test", None, None)
        results = handler.send()
        assert results == [(200, "ok"), (200, "ok")]
        assert mock_urlopen.call_count == 2
