import cbor2
import pytest

from tools.idc_diagnostic.synthetic_attribute_preview import (
    _fixture_response, preview_response,
)
from tools.idc_diagnostic.signed_items_lab import NAMESPACE


def test_preview_fixed_synthetic_attributes():
    result = preview_response(_fixture_response(consent=True), consent=True)
    assert result["attributes"] == {"sample_name": "TEST_PERSON", "sample_number": "TEST_001"}
    assert result["status"] == "synthetic_preview_only_not_verified"
    assert result["verified_identity"] is False
    assert result["production_write_allowed"] is False


def test_consent_required():
    result = preview_response(_fixture_response(consent=True), consent=False)
    assert result["attributes"] == {}
    assert result["status"] == "synthetic_consent_required"


def test_denied_disclosure():
    result = preview_response(_fixture_response(consent=False), consent=True)
    assert result["attributes"] == {}
    assert result["status"] == "synthetic_data_not_disclosed"


@pytest.mark.parametrize("mode", ["missing", "duplicate", "unexpected_value", "extra_document",
                                 "wrong_doc_type", "trailing", "bad_status"])
def test_invalid_data_never_partially_displayed(mode):
    raw = _fixture_response(consent=True)
    root = cbor2.loads(raw)
    doc = root["documents"][0]
    items = doc["issuerSigned"]["nameSpaces"][NAMESPACE]
    if mode == "missing":
        items.pop()
    elif mode == "duplicate":
        items[1] = items[0]
    elif mode == "unexpected_value":
        value = cbor2.loads(items[1].value)
        value["elementValue"] = "UNEXPECTED_VALUE"
        items[1] = cbor2.CBORTag(24, cbor2.dumps(value))
    elif mode == "extra_document":
        root["documents"].append(doc)
    elif mode == "wrong_doc_type":
        doc["docType"] = "unexpected"
    elif mode == "bad_status":
        root["status"] = True
    raw = cbor2.dumps(root)
    if mode == "trailing":
        raw += b"\x00"
    result = preview_response(raw, consent=True)
    assert result["attributes"] == {}
    assert result["status"] == "synthetic_response_rejected"
    assert result["verified_identity"] is False
    assert result["production_write_allowed"] is False
