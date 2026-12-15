"""Offline preview of fictional identity attributes in mDoc-shaped CBOR.

Only the fixed laboratory document and values are supported. No live capture,
BLE, external file input, authentication claims, storage or form writing.
"""
from __future__ import annotations

import json

from .signed_items_lab import DOC, NAMESPACE, _decode

_FIELDS = {
    "sample_name": "TEST_PERSON",
    "sample_number": "TEST_001",
}


def _fixture_response(*, consent: bool) -> bytes:
    import cbor2

    if consent is not True:
        return cbor2.dumps({
            "version": "1.0", "status": 0, "documentErrors": [{DOC: 0}],
        })
    items = [
        cbor2.CBORTag(24, cbor2.dumps({
            "digestID": index,
            "random": bytes([index + 1]) * 16,
            "elementIdentifier": key,
            "elementValue": value,
        }))
        for index, (key, value) in enumerate(_FIELDS.items())
    ]
    # Deliberately unsigned: this is a shape fixture, NOT a valid credential.
    return cbor2.dumps({
        "version": "1.0", "status": 0, "documents": [
            {"docType": DOC, "issuerSigned": {"nameSpaces": {NAMESPACE: items}}},
        ],
    })


def preview_response(raw: bytes, *, consent: bool) -> dict[str, object]:
    """Accept only the exact fictional field set; never return unknown values."""
    report: dict[str, object] = {
        "source": "synthetic_fixture_only",
        "verified_identity": False,
        "idc_verification_available": False,
        "production_write_allowed": False,
        "attributes": {},
        "status": "synthetic_consent_required",
    }
    if consent is not True:
        return report
    report["status"] = "synthetic_response_rejected"
    try:
        import cbor2

        root = _decode(raw)
        if not isinstance(root, dict) or root.get("version") != "1.0":
            return report
        if type(root.get("status")) is not int or root["status"] != 0:
            return report
        if root.get("documentErrors"):
            report["status"] = "synthetic_data_not_disclosed"
            return report
        if set(root) != {"version", "status", "documents"}:
            return report
        docs = root.get("documents")
        if not isinstance(docs, list) or len(docs) != 1:
            return report
        doc = docs[0]
        if not isinstance(doc, dict) or set(doc) != {"docType", "issuerSigned"}:
            return report
        if doc["docType"] != DOC:
            return report
        issuer = doc["issuerSigned"]
        if not isinstance(issuer, dict) or set(issuer) != {"nameSpaces"}:
            return report
        namespaces = issuer["nameSpaces"]
        if not isinstance(namespaces, dict) or set(namespaces) != {NAMESPACE}:
            return report
        items = namespaces[NAMESPACE]
        if not isinstance(items, list) or len(items) != len(_FIELDS):
            return report
        seen_ids, values = set(), {}
        for item in items:
            if not isinstance(item, cbor2.CBORTag) or item.tag != 24:
                return report
            data = _decode(item.value)
            if not isinstance(data, dict) or set(data) != {
                "digestID", "random", "elementIdentifier", "elementValue",
            }:
                return report
            index, salt = data["digestID"], data["random"]
            name, value = data["elementIdentifier"], data["elementValue"]
            if type(index) is not int or index < 0 or index > 0xFFFFFFFF or index in seen_ids:
                return report
            if not isinstance(salt, bytes) or not 16 <= len(salt) <= 128:
                return report
            if not isinstance(name, str) or name not in _FIELDS or name in values:
                return report
            if not isinstance(value, str) or value != _FIELDS[name]:
                return report
            seen_ids.add(index)
            values[name] = value
        if set(values) == set(_FIELDS):
            report["attributes"] = values
            report["status"] = "synthetic_preview_only_not_verified"
    except Exception:
        return report
    return report


def main() -> int:
    # Fixed generated input: no real documents or arguments accepted.
    import sys

    if len(sys.argv) != 1:
        print("Este laboratorio no admite archivos ni credenciales externas.")
        return 2
    report = preview_response(_fixture_response(consent=True), consent=True)
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "synthetic_preview_only_not_verified" else 2


if __name__ == "__main__":
    raise SystemExit(main())
