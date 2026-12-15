"""Public known-answer fixture, not IDC data.

ISO/IEC 18013-5:2021 D.5.1, printed pages 127 and 129.
https://law.resource.org/pub/us/cfr/ibr/inc/iec/iec.18013-5.2021.pdf
The Annex D ephemeral private scalars below are published TEST values.
Never use these keys in a live session. The transcript is an NFC example;
this tests the common KDF, not QR/BLE interoperability.
"""
from __future__ import annotations

import hashlib

# Public synthetic values, not keys from a real wallet.
_DEVICE_TEST_SCALAR = int("c1917a1579949a042f1ba9fc53a2df9b1bc47adf31c10f813ed75702d1c1f136", 16)
_READER_TEST_SCALAR = int("de3b4b9e5f72dd9b58406ae3091434da48a6f9fd010d88fcb0958e2cebec947c", 16)
_EXPECTED_SHARED = bytes.fromhex("6423502f843d8cda01fbd9fa46cb397534a740ab1ec3d1076fbcb12e1dca2589")
_EXPECTED_READER = bytes.fromhex("58d277d8719e62a1561d248f403f477e9e6c37bf5d5fc5126f8f4c727c22dfc9")
_EXPECTED_DEVICE = bytes.fromhex("81d170e07fbdac93c1a676242c2576124a380d87bb73ed9ce4834de2272cf409")
_TRANSCRIPT_HASH = "f823ac566e22b2106c9b7c02fadc7482e559a1de8a809b56c828779e6d67570e"
_TRANSCRIPT = bytes.fromhex("".join("""
d81859024183d8185858a20063312e30018201d818584ba4010220012158205a88
d182bce5f42efa59943f33359d2e8a968ff289d93e5fa444b624343167fe225820b16e8cf858ddc7690407ba61d
4c338237a8cfcf3de6aa672fc60a557aa32fc67d818584ba40102200121582060e3392385041f51403051f2415
531cb56dd3f999c71687013aac6768bc8187e225820e58deb8fdbe907f7dd5368245551a34796f7d2215c440c3
39bb0f7b67beccdfa8258c391020f487315d10209616301013001046d646f631a200c016170706c69636174696
f6e2f766e642e626c7565746f6f74682e6c652e6f6f6230081b28128b37282801021c015c1e580469736f2e6f7
2673a31383031333a646576696365656e676167656d656e746d646f63a20063312e30018201d818584ba401022
0012158205a88d182bce5f42efa59943f33359d2e8a968ff289d93e5fa444b624343167fe225820b16e8cf858dd
c7690407ba61d4c338237a8cfcf3de6aa672fc60a557aa32fc6758cd9102254872159102026372010211020461
6301013000110206616301036e6663005102046163010157001a201e016170706c69636174696f6e2f766e642e
626c7565746f6f74682e6c652e6f6f6230081b28078080bf2801021c021107c832fff6d26fa0beb34dfcd555d48
23a1c11010369736f2e6f72673a31383031333a6e66636e6663015a172b016170706c69636174696f6e2f766e6
42e7766612e6e616e57030101032302001324fec9a70b97ac9684a4e326176ef5b981c5e8533e5f00298cfccbc
35e700a6b020414
""".split()))


def check_reference() -> dict[str, object]:
    from cryptography.hazmat.primitives.asymmetric import ec
    from session_crypto import _derive

    reader = ec.derive_private_key(_READER_TEST_SCALAR, ec.SECP256R1())
    device = ec.derive_private_key(_DEVICE_TEST_SCALAR, ec.SECP256R1())
    keys = _derive(reader, device.public_key(), _TRANSCRIPT)
    reverse = _derive(device, reader.public_key(), _TRANSCRIPT)
    checks = {
        "transcript_fixture_intact": hashlib.sha256(_TRANSCRIPT).hexdigest() == _TRANSCRIPT_HASH,
        "ecdh_matches_reference": reader.exchange(ec.ECDH(), device.public_key()) == _EXPECTED_SHARED,
        "sk_reader_matches_reference": keys[0] == _EXPECTED_READER,
        "sk_device_matches_reference": keys[1] == _EXPECTED_DEVICE,
        "both_roles_match_reference": reverse == (_EXPECTED_READER, _EXPECTED_DEVICE),
    }
    return {
        "source": "iso_18013_5_2021_d5_1_public_test_vector",
        **checks,
        "status": "reference_vector_ok" if all(checks.values()) else "reference_vector_failed",
        "physical_ble_exchange": False,
        "verified_identity": False,
        "production_write_allowed": False,
    }
