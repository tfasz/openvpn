"""Manage the PKI config for the VPN server"""
import os
import shutil
import subprocess
from ovpn_util import load_config, read_file, render_template, set_file_permissions, write_file, ValidationException

MIN_CA_PASSPHRASE_LENGTH = 8

class PkiConfig:
    """Manage PKI config for VPN server"""
    def __init__(self, vpn_dir, pki_bin_dir):
        self.vpn_dir = vpn_dir
        self.pki_dir = os.path.join(self.vpn_dir, "pki")
        self.easyrsa_vars_file = os.path.join(self.pki_dir, "vars")
        self.easyrsa_bin = os.path.join(pki_bin_dir, "easyrsa")
        self.tls_crypt_key = os.path.join(self.pki_dir, "tls-crypt.key")
        self.ca_key_file = os.path.join(self.pki_dir, "private", "ca.key")

    def exec(self, cmd, passin=None, passout=None):
        """Execute command with proper easyrsa environment variables set."""
        env = {"EASYRSA_PKI": self.pki_dir}
        if passin:
            env["OVPN_CA_PASS"] = passin
            env["EASYRSA_PASSIN"] = "env:OVPN_CA_PASS"
        if passout:
            env["OVPN_CA_PASS"] = passout
            env["EASYRSA_PASSOUT"] = "env:OVPN_CA_PASS"
        args = cmd.split()
        with subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            proc.communicate()
            if proc.returncode > 0:
                raise RuntimeError(f"Command \"{cmd}\" failed with return code #{proc.returncode}.")

    def exec_pki(self, cmd, passin=None, passout=None):
        """Execute easyrsa command with proper environment variables set"""
        self.exec(f"{self.easyrsa_bin} {cmd}", passin=passin, passout=passout)

    def is_ca_key_present(self):
        """Return True if the CA private key file exists in the PKI directory."""
        return os.path.exists(self.ca_key_file)

    def is_ca_key_encrypted(self):
        """Return True if the CA private key exists and is encrypted with a passphrase."""
        if not self.is_ca_key_present():
            return False
        key_text = read_file(self.ca_key_file)
        return "-----BEGIN ENCRYPTED PRIVATE KEY-----" in key_text or "Proc-Type: 4,ENCRYPTED" in key_text

    def ensure_ca_key(self):
        """Ensure the PKI is initialized and the CA private key is available."""
        self.ensure_init()
        if not self.is_ca_key_present():
            raise ValidationException(
                f"CA private key not found at {self.ca_key_file}. "
                "If using an offline CA, restore ca.key temporarily or run this command on your offline CA host."
            )

    def verify_ca_passphrase(self, ca_passphrase):
        """Verify that ca_passphrase decrypts the CA private key without modifying PKI state."""
        result = subprocess.run(
            ["openssl", "pkey", "-in", self.ca_key_file, "-passin", "env:OVPN_CA_PASS", "-noout"],
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "OVPN_CA_PASS": ca_passphrase},
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            raise ValidationException("Invalid CA private key passphrase.")

    def _resolve_ca_passphrase(self, ca_passphrase=None):
        """Ensure the CA key is usable and return a verified passphrase if it is encrypted."""
        self.ensure_ca_key()
        if not self.is_ca_key_encrypted():
            return None
        resolved = ca_passphrase if ca_passphrase is not None else os.environ.get("OVPN_CA_PASSPHRASE")
        if not resolved:
            raise ValidationException(
                "CA private key is encrypted. Provide the passphrase interactively or via OVPN_CA_PASSPHRASE."
            )
        self.verify_ca_passphrase(resolved)
        return resolved

    def init(self, ca_passphrase=None):
        """
        Initialize the PKI for our VPN server using the relevant config. This will build the
        folder structure, create a certificate authority to sign certs, generate the server certs,
        and create a secret we will use for TLS encryption of our VPN control channel.
        """
        config = load_config(self.vpn_dir)

        if ca_passphrase is not None and len(ca_passphrase) < MIN_CA_PASSPHRASE_LENGTH:
            raise ValidationException(
                f"CA passphrase must be at least {MIN_CA_PASSPHRASE_LENGTH} characters."
            )

        # Provides a sufficient warning before erasing pre-existing files
        self.exec_pki("init-pki")

        # Write vars file to ensure key types are configured correctly
        write_file(self.easyrsa_vars_file, render_template("vars.j2", config))

        # Generate server CA (unencrypted by default; pass ca_passphrase / --passphrase to encrypt).
        # You can view the certificate details with: openssl x509 -text -noout -in ca.crt
        if ca_passphrase is None:
            self.exec_pki("build-ca nopass")
        else:
            # EasyRSA 3.2 requires both passin and passout for build-ca to encrypt and self-sign.
            self.exec_pki("build-ca", passin=ca_passphrase, passout=ca_passphrase)

        # Create our secret for the TLS crypt key
        self.exec(f"/usr/sbin/openvpn --genkey secret {self.tls_crypt_key}")
        os.chmod(self.tls_crypt_key, 0o600)

        # Generate an unencrypted server key so OpenVPN can boot unattended, then sign with the CA.
        # You can view the certificate details with: openssl x509 -text -noout -in issued/<vpn name>.crt
        self.exec_pki(f"gen-req {config['common_name']} nopass")
        self.exec_pki(f"sign-req server {config['common_name']}", passin=ca_passphrase)

        # Init CRL
        self.gen_crl(ca_passphrase=ca_passphrase)

    def _uses_legacy_nogroup(self):
        """Return True if server.conf still drops privileges to legacy 'group nogroup'."""
        server_conf = os.path.join(self.vpn_dir, "server.conf")
        if not os.path.exists(server_conf):
            return False
        return any(line.strip() == "group nogroup" for line in read_file(server_conf).splitlines())

    def gen_crl(self, ca_passphrase=None):
        """Generate the CRL for the server"""
        passin = self._resolve_ca_passphrase(ca_passphrase)
        # You can view the CRL details with: openssl crl -text -noout -in crl.pem
        self.exec_pki("gen-crl", passin=passin)

        # copy updated CRL from PKI dir to the VPN dir
        crl_dest = os.path.join(self.vpn_dir, "crl.pem")
        shutil.copy(os.path.join(self.pki_dir, "crl.pem"), crl_dest)
        if self._uses_legacy_nogroup():
            # Keep 0644 for un-migrated installs still running OpenVPN as nobody:nogroup
            print("Warning: server.conf uses legacy 'group nogroup'; keeping crl.pem world-readable (0644). "
                  "Update server.conf to 'user openvpn' / 'group openvpn' to enable 0640 permissions.")
            set_file_permissions(crl_dest, 0o644, group=None)
        else:
            set_file_permissions(crl_dest, 0o640)

    def ensure_init(self):
        """Ensure that the PKI directory exists"""
        if not os.path.exists(self.pki_dir):
            raise ValidationException("PKI config directory does not exist - have you run ovpn_initpki?")

    def gen_client(self, name, ca_passphrase=None):
        """Generate a client certificate for name"""
        passin = self._resolve_ca_passphrase(ca_passphrase)
        # Generate unencrypted client key and sign with the CA.
        # You can view the certificate details with: openssl x509 -text -noout -in issued/<name>.crt
        self.exec_pki(f"gen-req {name} nopass")
        self.exec_pki(f"sign-req client {name}", passin=passin)

    def revoke_client(self, name, ca_passphrase=None):
        """Revoke the client certificate for name"""
        passin = self._resolve_ca_passphrase(ca_passphrase)
        self.exec_pki(f"revoke {name}", passin=passin)
        self.gen_crl(ca_passphrase=passin)
