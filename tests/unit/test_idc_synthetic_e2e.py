"""QA26: end-to-end synthetic workflow, not a production IDC verifier.

No real credentials, BLE, external inputs or persistence. The wire envelope
below is an explicit LAB format retaining exact signed-item bytes, not an
ISO DeviceResponse implementation. All identity flags must remain false.
"""
import json

import cbor2
import pytest
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from tools.idc_diagnostic.device_auth_lab import (
    precheck_synthetic_device_auth,
    synthetic_transcript,
)
from tools.idc_diagnostic.mdoc_core import (
    SessionCipherState, build_device_request, build_session_establishment,
)
from tools.idc_diagnostic.signed_items_lab import DOC, NAMESPACE, _decode
from test_idc_qr_session_reference import material
from test_idc_device_auth_lab import _issuer, _payload, _sign
from test_idc_issuer_auth import NOW, _make_chain
from test_idc_signed_items_lab import _item

# A single fixed lab request with retention disabled. Nothing contacts a holder.
REQUEST = {NAMESPACE: ("sample_name", "sample_number")}


def _fixture():
    root, leaf, signer = _make_chain()
    device = ec.generate_private_key(ec.SECP256R1())
    items = (_item(0, "sample_name", "TEST_PERSON"), _item(1, "sample_number", "TEST_001"))
    transcript = synthetic_transcript()
    namespaces = cbor2.dumps(cbor2.CBORTag(24, b"\xa0"))
    issuer = _issuer(leaf, signer, items, device)
    signature = _sign(device, _payload(transcript, namespaces), detached=True)
    # Opaque byte strings intentionally preserve the exact signed data.
    response = {"lab_version": 1, "issuer": issuer, "items": list(items),
                "namespaces": namespaces, "signature": signature}
    return root, transcript, response


def _simulate_holder(packet, material, response, *, consent):
    # Tests use the fixed QR vector in memory; the holder simulation checks
    # what was sent rather than assuming the request is correct.
    envelope = _decode(packet)
    assert envelope["eReaderKey"].value == material.reader_cose_key
    request = _decode(AESGCM(material.sk_reader).decrypt(
        bytes(11) + b"\x01", envelope["data"], None,
    ))
    assert request["version"] == "1.0"
    assert len(request["docRequests"]) == 1
    items = _decode(request["docRequests"][0]["itemsRequest"].value)
    assert items == {"docType": DOC, "nameSpaces": {
        NAMESPACE: {"sample_name": False, "sample_number": False},
    }}
    # Local laboratory consent simulation; not an actual IDC authorization.
    body = response if consent is True else {"lab_version": 1, "denied": True}
    return AESGCM(material.sk_device).encrypt(
        bytes(7) + b"\x01" + bytes(3) + b"\x01", cbor2.dumps(body), None,
    )


def _check_reader(cipher, ciphertext, *, root, transcript):
    """Test harness; no raw values or secrets leave it."""
    report = {"lab_passed": False, "verified_identity": False,
              "idc_verification_available": False, "status": "lab_rejected"}
    try:
        body = _decode(cipher.decrypt_device_message(ciphertext))
        if body == {"lab_version": 1, "denied": True}:
            report["status"] = "lab_consent_denied"
            return report
        if not isinstance(body, dict) or set(body) != {
            "lab_version", "issuer", "items", "namespaces", "signature",
        } or type(body["lab_version"]) is not int or body["lab_version"] != 1:
            return report
        if not isinstance(body["items"], list) or not all(isinstance(x, bytes) for x in body["items"]):
            return report
        result = precheck_synthetic_device_auth(
            body["issuer"], trusted_iaca_der=root, items=tuple(body["items"]),
            transcript_bytes=transcript, namespaces_bytes=body["namespaces"],
            device_signature_bytes=body["signature"], when=NOW,
        )
        report.update(result)
        report["lab_passed"] = all(result.get(k) is True for k in (
            "issuer_auth_precheck_passed", "presented_item_digests_verified",
            "synthetic_device_signature_valid", "synthetic_session_binding_valid",
        )) and result["status"] == "synthetic_device_auth_precheck_passed_not_identity"
    except Exception:
        return report
    return report


def _exchange(material, response, *, consent=True):
    cipher = SessionCipherState(material)
    packet = build_session_establishment(
        material, cipher, build_device_request(doc_type=DOC, requested_namespaces=REQUEST),
    )
    return cipher, _simulate_holder(packet, material, response, consent=consent)


def _assert_redacted(report, passed):
    assert report["lab_passed"] is passed, report
    assert report["verified_identity"] is False
    assert report["idc_verification_available"] is False
    assert report.get("device_auth_verified", False) is False
    assert report.get("certificate_revocation_checked", False) is False
    assert "TEST_PERSON" not in json.dumps(report)
    assert "TEST_001" not in json.dumps(report)


def test_synthetic_workflow_passes(material):
    root, transcript, response = _fixture()
    cipher, data = _exchange(material, response)
    _assert_redacted(_check_reader(cipher, data, root=root, transcript=transcript), True)


def test_denied_consent_returns_no_attributes(material):
    root, transcript, response = _fixture()
    cipher, data = _exchange(material, response, consent=False)
    report = _check_reader(cipher, data, root=root, transcript=transcript)
    _assert_redacted(report, False)
    assert report["status"] == "lab_consent_denied"
    assert "issuer_auth_precheck_passed" not in report


@pytest.mark.parametrize("mode", ["wrong_root", "missing_root", "item_changed",
                                  "item_missing", "signature_changed", "issuer_changed",
                                  "different_transcript", "ciphertext_changed", "extra_field"])
def test_synthetic_workflow_fails_closed(material, mode):
    root, transcript, response = _fixture()
    if mode == "wrong_root":
        correct_root = x509.load_der_x509_certificate(root)
        root = _make_chain()[0]
        wrong_root = x509.load_der_x509_certificate(root)
        # Distinct DER alone is insufficient: different certificates could
        # share the same signing key. Assert independent public keys first.
        assert correct_root.public_key().public_numbers() != wrong_root.public_key().public_numbers()
    elif mode == "missing_root":
        root = None
    elif mode == "item_changed":
        response["items"][0] = _item(0, "sample_name", "TEST_PERSON", b"fedcba9876543210")
    elif mode == "item_missing":
        response["items"].pop()
    elif mode in ("signature_changed", "issuer_changed"):
        field = "signature" if mode == "signature_changed" else "issuer"
        parts = list(cbor2.loads(response[field]).value)
        parts[3] = bytes([parts[3][0] ^ 1]) + parts[3][1:]
        response[field] = cbor2.dumps(cbor2.CBORTag(18, parts))
    elif mode == "different_transcript":
        transcript = synthetic_transcript()
    elif mode == "extra_field":
        response["unexpected"] = "synthetic"
    cipher, data = _exchange(material, response)
    if mode == "ciphertext_changed":
        data = data[:-1] + bytes([data[-1] ^ 1])
    report = _check_reader(cipher, data, root=root, transcript=transcript)
    _assert_redacted(report, False)
    if mode == "wrong_root":
        assert report["status"] == "invalid_certificate_chain"
        assert report["issuer_auth_precheck_passed"] is False
        assert report["presented_item_digests_verified"] is False
        assert report["synthetic_device_signature_valid"] is False


def test_replayed_encrypted_response_rejected(material):
    root, transcript, response = _fixture()
    cipher, data = _exchange(material, response)
    _assert_redacted(_check_reader(cipher, data, root=root, transcript=transcript), True)
    _assert_redacted(_check_reader(cipher, data, root=root, transcript=transcript), False)
