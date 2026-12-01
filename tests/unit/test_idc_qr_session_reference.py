"""QA25.1: fixed synthetic QR vector, independently framed and calculated.

Public test scalars 1 (ephemeral holder), 2 (reader), 3 (static holder).
Never use these keys or this fixture in a real presentation.
"""
import base64

import cbor2
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from tools.idc_diagnostic.device_mac_precheck import DOC, inspect_mac_consistency
from tools.idc_diagnostic.mdoc_core import prepare_reader_session

ENGAGEMENT = bytes.fromhex(
    "a30063312e30018201d818584ba4010220012158206b17d1f2e12c4247f8bce6e563a440f277037d"
    "812deb33a0f4a13945d898c2962258204fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ece"
    "cbb6406837bf51f50281830201a300f401f50b50000102030405060708090a0b0c0d0e0f"
)

READER = bytes.fromhex(
    "a4010220012158207cf27b188d034f7e8a52380304b51ac3c08969e277f21b35a60b48fc47669978"
    "22582007775510db8ed040293d9ac69f7430dbba7dade63ce982299e04b79d227873d1"
)

STATIC = bytes.fromhex(
    "a4010220012158205ecbe4d1a6330a44c8f7ef951d4bf165e6c6b721efada985fb41661bc6e7fd6c"
    "2258208734640c4998ff7e374b06ce1a64a2ecd82ab036384fb83d9a79b127a27d5032"
)

TRANSCRIPT = bytes.fromhex(
    "d81858c983d8185874a30063312e30018201d818584ba4010220012158206b17d1f2e12c4247f8bc"
    "e6e563a440f277037d812deb33a0f4a13945d898c2962258204fe342e2fe1a7f9b8ee7eb4a7c0f9e"
    "162bce33576b315ececbb6406837bf51f50281830201a300f401f50b50000102030405060708090a"
    "0b0c0d0e0fd818584ba4010220012158207cf27b188d034f7e8a52380304b51ac3c08969e277f21b"
    "35a60b48fc4766997822582007775510db8ed040293d9ac69f7430dbba7dade63ce982299e04b79d"
    "227873d1f6"
)

PAYLOAD = bytes.fromhex(
    "d81858f9847444657669636541757468656e7469636174696f6e83d8185874a30063312e30018201"
    "d818584ba4010220012158206b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945"
    "d898c2962258204fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f502"
    "81830201a300f401f50b50000102030405060708090a0b0c0d0e0fd818584ba4010220012158207c"
    "f27b188d034f7e8a52380304b51ac3c08969e277f21b35a60b48fc4766997822582007775510db8e"
    "d040293d9ac69f7430dbba7dade63ce982299e04b79d227873d1f6756f72672e69736f2e31383031"
    "332e352e312e6d444cd81841a0"
)

EMAC = bytes.fromhex(
    "eb867219d8a1346588b39dcf2c0a06d2a99d49aef54ac447827b5cc7c27a6c11"
)

MAC = bytes.fromhex(
    "9e43cf8ed1df3161688a4b290db74c42061bd9733f27c03a40efcd465a8e3bc2"
)

SK_READER = bytes.fromhex(
    "41a4409bd853e7bf4abb5444502ca096382a619592794bb11bcb4e8deecee161"
)

SK_DEVICE = bytes.fromhex(
    "64820216d7e8cc8c26950a15dd35a6be74ff709863988d4437b554dd0005b72a"
)


@pytest.fixture
def material(monkeypatch):
    # Scope the deterministic test key to reader preparation ONLY. Other
    # synthetic issuers and devices must use independent random keys.
    with monkeypatch.context() as scoped:
        scoped.setattr(ec, "generate_private_key", lambda *_: ec.derive_private_key(2, ec.SECP256R1()))
        return prepare_reader_session(b"mdoc:" + base64.urlsafe_b64encode(ENGAGEMENT).rstrip(b"="))


def _response():
    mso = {"version": "1.0", "docType": DOC,
           "deviceKeyInfo": {"deviceKey": cbor2.loads(STATIC)}}
    return {"version": "1.0", "status": 0, "documents": [{
        "docType": DOC,
        "issuerSigned": {"issuerAuth": [b"", {}, cbor2.dumps(cbor2.CBORTag(24, cbor2.dumps(mso))), b""]},
        "deviceSigned": {"nameSpaces": cbor2.CBORTag(24, b"\xa0"),
                         "deviceAuth": {"deviceMac": [bytes.fromhex("a10105"), {}, None, MAC]}},
    }]}


def test_qr_reader_session_matches_fixed_vector(material):
    assert material.reader_cose_key == READER
    assert material.session_transcript == TRANSCRIPT
    assert material.sk_reader == SK_READER
    assert material.sk_device == SK_DEVICE


def test_qr_device_mac_matches_fixed_vector(material):
    report = inspect_mac_consistency(_response(), material)
    assert report["mdl_mac_consistency_checked"]
    assert report["mdl_mac_matches_untrusted_mso_key"]


def test_qr_device_mac_rejects_ephemeral_in_place_of_static(material):
    response = _response()
    issuer = response["documents"][0]["issuerSigned"]["issuerAuth"]
    mso = cbor2.loads(cbor2.loads(issuer[2]).value)
    engagement = cbor2.loads(ENGAGEMENT)
    mso["deviceKeyInfo"]["deviceKey"] = cbor2.loads(engagement[1][1].value)
    issuer[2] = cbor2.dumps(cbor2.CBORTag(24, cbor2.dumps(mso)))
    report = inspect_mac_consistency(response, material)
    assert report["mdl_mac_consistency_checked"]
    assert not report["mdl_mac_matches_untrusted_mso_key"]
