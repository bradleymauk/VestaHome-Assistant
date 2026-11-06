"""Native cryptography fixture. Only synthetic credentials and ephemeral keys."""

import base64
import hashlib
import uuid
from types import SimpleNamespace

import pytest
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from custom_components.vestahome.guided_enrollment_crypto import (
    claim_transcript,
    seal_credential,
    verify_claim,
)


def _key():
    private = ec.generate_private_key(ec.SECP256R1())
    public = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private, public


def _decode(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def test_only_approved_client_can_bind_the_separate_delivery_key():
    client, signing = _key()
    recipient, delivery = _key()
    installation, public = _key()
    pending = SimpleNamespace(
        proved=False,
        consent=None,
        request_id=uuid.uuid4(),
        request=SimpleNamespace(operation=uuid.uuid4(), client_key=signing),
    )
    origin = "http://assistant.invalid:8123/"
    claim = claim_transcript(origin, pending, public, delivery)
    signature = client.sign(claim, ec.ECDSA(hashes.SHA256()))
    with pytest.raises(ValueError):
        verify_claim(origin, pending, public, delivery, signature)
    pending.proved = True
    assert verify_claim(origin, pending, public, delivery, signature) == claim
    with pytest.raises(InvalidSignature):
        verify_claim("http://wrong.invalid:8123/", pending, public, delivery, signature)
    with pytest.raises(ValueError):
        verify_claim(origin, pending, public, signing, signature)
    credential = b"synthetic credential"
    sealed = seal_credential(installation, delivery, claim, credential)
    ephemeral = _decode(sealed["ephemeral_key"])
    nonce = _decode(sealed["nonce"])
    ciphertext = _decode(sealed["ciphertext"])
    proof = (
        f"vestahome-enrollment-envelope-v1\n{hashlib.sha256(claim).hexdigest()}\n"
        f"{hashlib.sha256(ephemeral).hexdigest()}\n{nonce.hex()}\n"
        f"{hashlib.sha256(ciphertext).hexdigest()}\n"
    ).encode("ascii")
    installation.public_key().verify(_decode(sealed["signature"]), proof, ec.ECDSA(hashes.SHA256()))
    secret = recipient.exchange(ec.ECDH(), serialization.load_der_public_key(ephemeral))
    key = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=hashlib.sha256(claim).digest(),
        info=b"vestahome-enrollment-credential-v1",
    ).derive(secret)
    assert AESGCM(key).decrypt(nonce, ciphertext, claim) == credential
    with pytest.raises(InvalidTag):
        AESGCM(key).decrypt(nonce, ciphertext, claim + b"x")
