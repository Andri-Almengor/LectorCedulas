"""Independent proximity session primitives; no network or attribute retrieval.

Only the local preflight accepts an engagement from a real QR. The encrypted
exchange below runs entirely in memory against a fictional holder. This is
not a production verifier or proof of ISO interoperability.
"""
from __future__ import annotations

import base64
import hashlib
import io
from dataclasses import dataclass, field
from uuid import UUID

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from hardware import parse_engagement

_LIMIT = 32768


def decode(raw: bytes):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= _LIMIT:
        raise ValueError("invalid_cbor_size")
    stream = io.BytesIO(raw)
    value = cbor2.CBORDecoder(
        stream, allow_duplicate_keys=False, allow_indefinite=False,
        max_depth=16, read_size=1,
    ).decode()
    if stream.read(1):
        raise ValueError("trailing_cbor")
    return value


def _public_bytes(key: ec.EllipticCurvePublicKey) -> bytes:
    point = key.public_numbers()
    return cbor2.dumps({
        1: 2, -1: 1,
        -2: point.x.to_bytes(32, "big"),
        -3: point.y.to_bytes(32, "big"),
    })


def _public_key(raw: bytes) -> ec.EllipticCurvePublicKey:
    obj = decode(raw)
    if not isinstance(obj, dict) or type(obj.get(1)) is not int or obj[1] != 2:
        raise ValueError("unsupported_key_type")
    if type(obj.get(-1)) is not int or obj[-1] != 1 or -4 in obj:
        raise ValueError("unsupported_curve_or_private_key")
    x, y = obj.get(-2), obj.get(-3)
    if not isinstance(x, bytes) or len(x) != 32 or not isinstance(y, bytes) or len(y) != 32:
        raise ValueError("invalid_point_encoding")
    return ec.EllipticCurvePublicNumbers(
        int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1(),
    ).public_key()


def _engagement_material(raw: bytes):
    # Reuse only the new project's bounded engagement shape check.
    parse_engagement(raw)
    body = raw.strip(b"\x00\r\n \t")[5:]
    engagement = base64.b64decode(body + b"=" * (-len(body) % 4), altchars=b"-_", validate=True)
    root = decode(engagement)
    security = root[1]
    return engagement, _public_key(security[1].value)


def _transcript(engagement: bytes, reader_public: bytes) -> bytes:
    # QR handover: null. Hash the tagged, serialized transcript, not the array alone.
    return cbor2.dumps(cbor2.CBORTag(24, cbor2.dumps([
        cbor2.CBORTag(24, engagement),
        cbor2.CBORTag(24, reader_public),
        None,
    ])))


def _derive(private, peer, transcript: bytes) -> tuple[bytes, bytes]:
    shared = private.exchange(ec.ECDH(), peer)
    salt = hashlib.sha256(transcript).digest()

    def key(info: bytes):
        return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=info).derive(shared)

    return key(b"SKReader"), key(b"SKDevice")


@dataclass(repr=False)
class OneExchange:
    """One outbound and one inbound message; never retry under the same nonce."""

    _send_key: bytes = field(repr=False)
    _receive_key: bytes = field(repr=False)
    reader: bool
    _sent: bool = False
    _received: bool = False

    def _nonce(self, outgoing: bool) -> bytes:
        direction = 0 if self.reader == outgoing else 1
        return direction.to_bytes(8, "big") + (1).to_bytes(4, "big")

    def seal(self, plain: bytes) -> bytes:
        if self._sent or not isinstance(plain, bytes) or not 1 <= len(plain) <= _LIMIT:
            raise ValueError("outgoing_message_not_allowed")
        self._sent = True
        return AESGCM(self._send_key).encrypt(self._nonce(True), plain, None)

    def open(self, encrypted: bytes) -> bytes:
        if self._received:
            raise ValueError("incoming_message_already_consumed")
        self._received = True
        if not isinstance(encrypted, bytes) or not 17 <= len(encrypted) <= _LIMIT + 16:
            raise ValueError("invalid_ciphertext")
        return AESGCM(self._receive_key).decrypt(self._nonce(False), encrypted, None)


def _reader(raw: bytes):
    engagement, holder_key = _engagement_material(raw)
    reader = ec.generate_private_key(ec.SECP256R1())
    encoded = _public_bytes(reader.public_key())
    sk_reader, sk_holder = _derive(reader, holder_key, _transcript(engagement, encoded))
    return encoded, OneExchange(sk_reader, sk_holder, True)


def local_preflight(raw: bytes) -> dict[str, object]:
    """Validate the QR's ephemeral P-256 point and derive session keys locally."""
    _encoded, _exchange = _reader(raw)
    return {
        "ephemeral_key_valid": True,
        "session_keys_derived_locally": True,
        "encrypted_request_transmitted": False,
        "attribute_request_sent": False,
        "verified_identity": False,
        "production_write_allowed": False,
        "status": "local_session_preflight_ok",
    }


def _fixture():
    holder = ec.generate_private_key(ec.SECP256R1())
    engagement = cbor2.dumps({
        0: "1.0", 1: [1, cbor2.CBORTag(24, _public_bytes(holder.public_key()))],
        2: [[2, 1, {0: True, 1: False, 10: UUID(int=1).bytes}]],
    })
    raw = b"mdoc:" + base64.urlsafe_b64encode(engagement).rstrip(b"=")
    return holder, engagement, raw


def _holder(private, engagement: bytes, reader_public: bytes) -> OneExchange:
    sk_reader, sk_holder = _derive(
        private, _public_key(reader_public), _transcript(engagement, reader_public),
    )
    return OneExchange(sk_holder, sk_reader, False)


def simulate_exchange(*, consent: bool) -> dict[str, object]:
    """Fixed fictional payloads, no BLE, no real data or disclosure inference."""
    holder_key, engagement, raw = _fixture()
    reader_public, reader = _reader(raw)
    holder = _holder(holder_key, engagement, reader_public)
    request = {"lab": "request", "fields": ["demo"]}
    request_packet = cbor2.dumps({
        "eReaderKey": cbor2.CBORTag(24, reader_public),
        "data": reader.seal(cbor2.dumps(request)),
    })
    received = decode(request_packet)
    request_ok = decode(holder.open(received["data"])) == request
    if not request_ok:
        raise ValueError("synthetic_request_mismatch")
    response = {"lab": "response", "demo": "FICTICIO"} if consent is True else {"lab": "denied"}
    reply = cbor2.dumps({"data": holder.seal(cbor2.dumps(response))})
    reply_ok = decode(reader.open(decode(reply)["data"])) == response
    if not reply_ok:
        raise ValueError("synthetic_response_mismatch")
    return {
        "source": "synthetic_memory_exchange",
        "request_authenticated": request_ok,
        "response_authenticated": reply_ok,
        "simulated_disclosure": consent is True,
        "real_attributes_received": False,
        "verified_identity": False,
        "production_write_allowed": False,
        "status": "synthetic_session_ok" if consent is True else "synthetic_disclosure_denied",
    }
