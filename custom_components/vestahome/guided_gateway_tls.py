"""Server TLS for the Assistant-owned LAN carrier, separate from HA HTTPS."""

import datetime
import os
import ssl
import tempfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.x509.oid import NameOID

from .guided_gateway_stream import PROTOCOL


def installation_context(installation):
    """Use the previously proved installation key; never replace a broken identity."""
    key = installation.load_or_create()
    now = datetime.datetime.now(datetime.UTC)
    identity = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "VestaHome Assistant")])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(identity)
        .issuer_name(identity)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.set_alpn_protocols([PROTOCOL])
    context.num_tickets = 0
    # OpenSSL's Python API loads chain files by path. The temporary directory
    # sits under the existing private installation directory and is removed
    # immediately after OpenSSL has loaded the key.
    with tempfile.TemporaryDirectory(dir=installation.directory) as directory:
        root = Path(directory)
        leaf, private = root / "leaf.pem", root / "key.pem"
        leaf.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
        with os.fdopen(
            os.open(private, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as output:
            output.write(
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
        context.load_cert_chain(leaf, private)
    return context
