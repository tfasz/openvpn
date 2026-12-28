"""Manage the PKI config for the VPN server"""
import os
import shutil
from subprocess import Popen, PIPE
from ovpn_util import load_config, read_file, render_template, set_file_permissions, write_file, ValidationException

class PkiConfig:
    """Manage PKI config for VPN server"""
    def __init__(self, vpn_dir, pki_bin_dir):
        self.vpn_dir = vpn_dir
        self.pki_dir = os.path.join(self.vpn_dir, "pki")
        self.easyrsa_vars_file = os.path.join(self.pki_dir, "vars")
        self.easyrsa_bin = os.path.join(pki_bin_dir, "easyrsa")
        self.tls_crypt_key = os.path.join(self.pki_dir, "tls-crypt.key")

    def exec(self, cmd):
        """Execute command with proper easyrsa environment variables set."""
        env = {"EASYRSA_PKI":self.pki_dir}
        args = cmd.split()
        with Popen(args, env=env, stdout=PIPE,  stderr=PIPE) as proc:
            proc.communicate()
            if proc.returncode > 0:
                raise RuntimeError(f"Command \"{cmd}\" failed with return code #{proc.returncode}.")

    def exec_pki(self, cmd):
        """Execute easyrsa command with proper environment variables set"""
        self.exec(f"{self.easyrsa_bin} {cmd}")

    def init(self):
        """
        Initialize the PKI for our VPN server using the relevant config. This will build the
        folder structure, create a certificate authority to sign certs, generate the server certs,
        and create a secret we will use for TLS encryption of our VPN control channel.
        """
        config = load_config(self.vpn_dir)

        # Provides a sufficient warning before erasing pre-existing files
        self.exec_pki("init-pki")

        # Write vars file to ensure key types are configured correctly
        write_file(self.easyrsa_vars_file, render_template("vars.j2", config))

        # Generate server CA - don't set password on CA to keep it simple. Anyone with
        # access to this container will be able to generate client credentials.
        # You can view the certificate details with: openssl x509 -text -noout -in ca.crt
        self.exec_pki("build-ca nopass")

        # Create our secret for the TLS crypt key
        self.exec(f"/usr/sbin/openvpn --genkey secret {self.tls_crypt_key}")
        os.chmod(self.tls_crypt_key, 0o600)

        # For a server key with a password, manually init; this is autopilot
        # You can view the certificate details with: openssl x509 -text -noout -in issued/<vpn name>.crt
        self.exec_pki(f"build-server-full {config['common_name']} nopass")

        # Init CRL
        self.gen_crl()

    def _uses_legacy_nogroup(self):
        """Return True if server.conf still drops privileges to legacy 'group nogroup'."""
        server_conf = os.path.join(self.vpn_dir, "server.conf")
        if not os.path.exists(server_conf):
            return False
        return any(line.strip() == "group nogroup" for line in read_file(server_conf).splitlines())

    def gen_crl(self):
        """Generate the CRL for the server"""
        # You can view the CRL details with: openssl crl -text -noout -in crl.pem
        self.exec_pki("gen-crl")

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

    def gen_client(self, name):
        """Generate a client certificate for name"""
        self.ensure_init()
        # You can view the certificate details with: openssl x509 -text -noout -in issued/<name>.crt
        self.exec_pki(f"build-client-full {name} nopass")

    def revoke_client(self, name):
        """Revoke the client certificate for name"""
        self.ensure_init()
        self.exec_pki(f"revoke {name}")
        self.gen_crl()
