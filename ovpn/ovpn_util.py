"""Utility functions used across our various scripts."""
import grp
import json
import os
import subprocess
from datetime import datetime
import click
from jinja2 import Environment, FileSystemLoader

OPENVPN_GROUP = "openvpn"

class ValidationException(Exception):
    """Exception used when validation issues occur."""

def get_vpn_config_file(vpn_dir, config_file_name):
    """Get the file name for our VPN config file"""
    return os.path.join(vpn_dir, config_file_name)

def config_exists(vpn_dir, config_file_name="config.json"):
    """Check if our VPN config file exists"""
    return os.path.exists(os.path.join(vpn_dir, config_file_name))

def load_config(vpn_dir, config_file_name="config.json"):
    """Load the contents of the VPN config and return as dictionary"""
    if not config_exists(vpn_dir, config_file_name):
        raise ValidationException("No config file exists - have you run ovpn_genconfig?")
    config_file = get_vpn_config_file(vpn_dir, config_file_name)
    config = load_json(config_file)
    config.setdefault("enforcePQC", False)
    config.setdefault("tlsCryptV2", False)
    return config

def load_json(json_file):
    """Load a JSON file and return as dictionary"""
    with open(json_file, "r", encoding="utf8") as file:
        return json.load(file)

def read_file(file_path):
    """Read the contents of a file into a string"""
    with open(file_path, 'r', encoding="utf8") as file:
        return file.read()

def read_x509(file_path):
    """Read the X509 certificate value from a file using OpenSSL"""
    result = subprocess.run(["openssl", "x509", "-in", file_path], capture_output=True, check=True)
    return result.stdout.decode()

def read_x509_end_date(file_path):
    """Read the X509 certificate end date from a file using OpenSSL"""
    # This is currently only used by tests but by having it here we can run tests on it.
    # openssl x509 -enddate -noout -in <file>.crt
    # notAfter=Jan 13 21:23:58 2033 GMT
    result = subprocess.run(["openssl", "x509", "-enddate", "-noout", "-in", file_path], capture_output=True, check=True)
    date_line = result.stdout.decode().strip()
    return parse_openssl_date(date_line)

def read_crl_next_update_date(file_path):
    """Read the CRL next update date from a file using OpenSSL"""
    # This is currently only used by tests but by having it here we can run tests on it.
    # openssl crl -nextupdate -noout -in crl.pem
    # nextUpdate=Jan 13 21:23:58 2033 GMT
    result = subprocess.run(["openssl", "crl", "-nextupdate", "-noout", "-in", file_path], capture_output=True, check=True)
    date_line = result.stdout.decode().strip()
    return parse_openssl_date(date_line)

def parse_openssl_date(date_line):
    """Parse a date line string returned by OpenSSL into datetime"""
    date_string = date_line.split("=")[1]
    return datetime.strptime(date_string, "%b %d %H:%M:%S %Y %Z")

def render_template(template_file, template_data):
    """Render a template from the provided template file name and data"""
    template_dir = os.path.join(os.path.dirname(__file__), 'templates')
    env = Environment(loader = FileSystemLoader(template_dir), autoescape = True)
    template = env.get_template(template_file)
    return template.render(template_data)

def get_ca_passphrase(confirm=False):
    """Return CA passphrase from OVPN_CA_PASSPHRASE env var or interactive prompt on stderr."""
    passphrase = os.environ.get("OVPN_CA_PASSPHRASE")
    if passphrase:
        return passphrase
    return click.prompt(
        "Enter CA private key passphrase",
        hide_input=True,
        confirmation_prompt=confirm,
        err=True,
    )

def set_file_permissions(file_path, mode, group=OPENVPN_GROUP):
    """Set file mode and, when available and permitted, assign group ownership."""
    os.chmod(file_path, mode)
    if group is not None:
        try:
            gid = grp.getgrnam(group).gr_gid
            os.chown(file_path, -1, gid)
        except (KeyError, PermissionError):
            pass

def save_config(data, vpn_dir, config_file_name="config.json"):
    """Save our config file with restricted permissions for the openvpn group"""
    config_file = get_vpn_config_file(vpn_dir, config_file_name)
    write_json(config_file, data)
    set_file_permissions(config_file, 0o640)

def write_file(file_path, contents):
    """Write the contents of a string to specified file name"""
    with open(file_path, "w", encoding="utf8") as file:
        file.write(contents)

def write_json(file_path, data):
    """Write the contents of a dict to specified file name"""
    with open(file_path, "w", encoding="utf8") as file:
        json.dump(data, file, indent=2)
