#!/usr/bin/env python3
# pylint: disable=too-many-function-args
"""
Handle notifications on VPN connect and disconnect events.
"""

import http.client
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from ovpn_util import load_config

HTTP_ERRORS = (urllib.error.URLError, http.client.HTTPException, OSError, ValueError)

def validate_http_url(url):
    """Ensure the notification URL uses an http or https scheme with a host."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid notification URL: {url}")

def parse_headers(raw_headers):
    """Parse custom HTTP headers from a dict or list of 'Key: Value' strings."""
    if not raw_headers:
        return {}
    if isinstance(raw_headers, dict):
        return {str(k).strip(): str(v).strip() for k, v in raw_headers.items() if str(k).strip()}
    headers = {}
    for entry in raw_headers:
        if ":" not in entry:
            print(f"Ignoring malformed notification header: {entry}")
            continue
        key, value = entry.split(":", 1)
        key = key.strip()
        if key:
            headers[key] = value.strip()
    return headers

class NotificationHandler:
    """Manage notifications"""
    def __init__(self, vpn_dir, event_type, connect_time, duration, client_ip, client_name, bytes_sent, bytes_received):
        """Notify subscribers on client connect and disconnect events."""
        self.msg = None
        self.title = None
        self.handlers = []
        # Based on config set our notification processors
        config = load_config(vpn_dir)
        if config.get("slack_notify_url"):
            self.handlers.append(SlackNotification(config["slack_notify_url"]))
        if config.get("notify_url"):
            self.handlers.append(HttpNotification(config["notify_url"], headers=config.get("notify_headers")))

        # Based on event type setup message details
        if event_type == "client-connect":
            self.title = "OpenVPN Connect"
            self.msg = f"User {client_name} connected @ {connect_time} from {client_ip}"
        elif event_type == "client-disconnect":
            dur = get_duration_text(duration)
            self.title = "OpenVPN Disconnect"
            self.msg = f"User {client_name} disconnected after {dur}, sent: {bytes_sent:,.0f}, received: {bytes_received:,.0f}"

    def set_handler(self, handler):
        """Override default notification handler (currently used for testing)"""
        self.handlers = [handler] if handler else []

    def send(self):
        """Send our message to all configured handlers (fail-open on errors)."""
        if not self.handlers or not self.msg:
            return None
        results = []
        for handler in self.handlers:
            if isinstance(handler, HttpNotification):
                results.append(handler.send(self.msg, title=self.title))
            else:
                results.append(handler.send(self.msg))
        return results[0] if len(results) == 1 else results

def _post_notification(label, url, data, headers, timeout):
    """Send an HTTP POST notification and fail open on network/HTTP errors."""
    try:
        validate_http_url(url)
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as response:
            status = response.status
            body = response.read().decode("utf-8", errors="replace")
        print(f"{label} notification status #{status}:{body}")
        return status, body
    except HTTP_ERRORS as ex:
        print(f"{label} notification failed: {ex}")
        return None

class SlackNotification:
    """Send a webhook notification to Slack"""
    def __init__(self, url, timeout=5):
        """Init our client"""
        self.url = url
        self.timeout = timeout

    def send(self, msg):
        """Send our notification (fail-open on network/HTTP errors)"""
        payload = json.dumps({"text": msg}).encode("utf-8")
        return _post_notification("Slack", self.url, payload, {"Content-Type": "application/json"}, self.timeout)

class HttpNotification:
    """Send a generic HTTP POST notification (compatible with ntfy and similar services)"""
    def __init__(self, url, headers=None, timeout=5):
        """Init our generic HTTP client"""
        self.url = url
        self.headers = parse_headers(headers)
        self.timeout = timeout

    def send(self, msg, title=None):
        """Send plain-text HTTP POST notification (fail-open on network/HTTP errors)"""
        req_headers = {"Content-Type": "text/plain; charset=utf-8"}
        if title:
            req_headers["Title"] = title
        req_headers.update(self.headers)

        # Optional bearer token via environment variable (avoids storing secrets in config.json)
        env_token = os.environ.get("OVPN_NOTIFY_TOKEN")
        has_auth = any(k.lower() == "authorization" for k in req_headers)
        if env_token and not has_auth:
            req_headers["Authorization"] = f"Bearer {env_token}"

        return _post_notification("HTTP", self.url, msg.encode("utf-8"), req_headers, self.timeout)

def get_duration_text(duration):
    """Get a friendly text string for the connected duration"""
    if duration < (60 * 2):
        return str(duration) + "s"
    if duration < (60 * 60 * 2):
        return str(round(duration/60)) + "m"
    return str(round(duration/3600)) + "h"
