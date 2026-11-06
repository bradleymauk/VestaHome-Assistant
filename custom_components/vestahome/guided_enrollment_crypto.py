"""Proof-bound credential encryption for guided enrollment."""

import hashlib
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .guided_enrollment_identity import _encode

_INFO = b"vestahome-enrollment-credential-v1"


def _hash(value):
    return hashlib.sha256(value).hexdigest()


def _public(key):
    return key.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def _read_key(raw):
    key = serialization.load_der_public_key(raw)
    if (
        not isinstance(key, ec.EllipticCurvePublicKey)
        or not isinstance(key.curve, ec.SECP256R1)
        or _public(key) != raw
    ):
        raise ValueError("Invalid enrollment delivery key")
    return key


def claim_transcript(origin, pending, installation_public, delivery_public):
    """Require a separate recipient key and bind it to the signed request."""
    signing = pending.request.client_key
    if delivery_public == signing:
        raise ValueError("Enrollment signing and delivery keys must be distinct")
    return (
        f"vestahome-enrollment-delivery-claim-v1\n{origin}\n{pending.request.operation}\n"
        f"{pending.request_id}\n{_hash(signing)}\n{_hash(installation_public)}\n"
        f"{_hash(delivery_public)}\n"
    ).encode("ascii")


def verify_claim(origin, pending, installation_public, delivery_public, signature):
    """Return a transcript only after the proved client signs its recipient key."""
    if not pending.proved:
        raise ValueError("Enrollment signing key was not proved")
    _read_key(delivery_public)
    message = claim_transcript(origin, pending, installation_public, delivery_public)
    signing_key = _read_key(pending.request.client_key)
    signing_key.verify(signature, message, ec.ECDSA(hashes.SHA256()))
    return message


def seal_credential(installation_key, delivery_public, claim, credential):
    """Seal one approved credential; return only signed ciphertext and public data."""
    if type(credential) is not bytes or not 0 < len(credential) <= 4096:
        raise ValueError("Invalid enrollment credential")
    recipient = _read_key(delivery_public)
    ephemeral = ec.generate_private_key(ec.SECP256R1())
    public = _public(ephemeral.public_key())
    secret = ephemeral.exchange(ec.ECDH(), recipient)
    cipher_key = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=hashlib.sha256(claim).digest(),
        info=_INFO,
    ).derive(secret)
    nonce = os.urandom(12)
    ciphertext = AESGCM(cipher_key).encrypt(nonce, credential, claim)
    proof = (
        f"vestahome-enrollment-envelope-v1\n{_hash(claim)}\n{_hash(public)}\n"
        f"{nonce.hex()}\n{_hash(ciphertext)}\n"
    ).encode("ascii")
    signature = installation_key.sign(proof, ec.ECDSA(hashes.SHA256()))
    return {
        "version": 1,
        "installation_key": _encode(_public(installation_key.public_key())),
        "ephemeral_key": _encode(public),
        "nonce": _encode(nonce),
        "ciphertext": _encode(ciphertext),
        "signature": _encode(signature),
    }
