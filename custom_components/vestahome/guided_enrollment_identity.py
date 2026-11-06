"""Installation signing identity for first-contact enrollment."""

import base64
import hashlib
import os
import stat
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from .library_database import _off_loop


class InstallationKey:
    """A missing key in an existing identity directory fails closed."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / "signing-key.der"

    def load_or_create(self):
        _off_loop()
        try:
            self.directory.mkdir(mode=0o700)
        except FileExistsError:
            if self.directory.is_symlink() or not self.directory.is_dir():
                raise ValueError("Enrollment identity unavailable") from None
            return self._load()
        key = ec.generate_private_key(ec.SECP256R1())
        raw = key.private_bytes(
            serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        for directory in (self.directory, self.directory.parent):
            descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        return key

    def _load(self):
        descriptor = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as stream:
            mode = os.fstat(stream.fileno()).st_mode
            if not stat.S_ISREG(mode) or mode & 0o077:
                raise ValueError("Enrollment identity unavailable")
            raw = stream.read(513)
        if not raw or len(raw) > 512:
            raise ValueError("Enrollment identity unavailable")
        key = serialization.load_der_private_key(raw, password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            raise ValueError("Enrollment identity unavailable")
        return key


def sign_installation(key, origin, pending):
    """Bind installation proof to the exact LAN origin and pending client key."""
    public = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    client_hash = hashlib.sha256(pending.request.client_key).hexdigest()
    server_hash = hashlib.sha256(public).hexdigest()
    operation = pending.request.operation
    request_id = pending.request_id
    transcript = (
        f"vestahome-enrollment-installation-proof-v1\n{origin}\n{operation}\n"
        f"{request_id}\n{client_hash}\n{server_hash}\n"
    ).encode("ascii")
    signature = key.sign(transcript, ec.ECDSA(hashes.SHA256()))
    return {
        "version": 1,
        "origin": origin,
        "operation": str(operation),
        "request": str(request_id),
        "installation_key": _encode(public),
        "signature": _encode(signature),
    }


def _encode(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")
