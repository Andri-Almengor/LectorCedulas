"""One-shot interoperability probe for a Multipaz synthetic mDL.

Only use with a test document in Multipaz TestApp, not a real IDC or other
production credential. The holder must approve disclosure on the phone.
No ReaderAuth substitution, retention, raw attribute output or retries.
"""
from __future__ import annotations

import argparse
import asyncio
import json

from fragment_transport import Assembly, fragment
from hardware import _REQUIRED, _find_device, capture_com, parse_engagement
from session_crypto import _reader, decode

_DOC = "org.iso.18013.5.1.mDL"
_NS = "org.iso.18013.5.1"
_ELEMENT = "issuing_country"


def make_request() -> bytes:
    import cbor2

    items = {"docType": _DOC, "nameSpaces": {_NS: {_ELEMENT: False}}}
    return cbor2.dumps({
        "version": "1.0", "docRequests": [{"itemsRequest": cbor2.CBORTag(24, cbor2.dumps(items))}],
    })


def inspect_response(raw: bytes) -> dict[str, object]:
    """Categorical response only; do not return or record any attribute value."""
    import cbor2

    obj = decode(raw)
    if not isinstance(obj, dict) or obj.get("version") != "1.0" or type(obj.get("status")) is not int:
        raise ValueError("invalid_device_response")
    report = {
        "device_response_recognized": True,
        "response_status_zero": obj["status"] == 0,
        "document_present": False,
        "requested_item_present": False,
        "requested_item_not_returned": False,
        "unexpected_items_present": False,
    }
    if obj["status"] != 0:
        return report
    docs = obj.get("documents", [])
    if not isinstance(docs, list) or len(docs) != 1:
        return report
    doc = docs[0]
    if not isinstance(doc, dict) or doc.get("docType") != _DOC:
        return report
    report["document_present"] = True
    errors = doc.get("errors", {})
    if isinstance(errors, dict) and isinstance(errors.get(_NS), dict):
        code = errors[_NS].get(_ELEMENT)
        report["requested_item_not_returned"] = type(code) is int and code == 0
    issuer = doc.get("issuerSigned", {})
    spaces = issuer.get("nameSpaces", {}) if isinstance(issuer, dict) else {}
    if not isinstance(spaces, dict):
        raise ValueError("invalid_namespaces")
    count = 0
    for ns, items in spaces.items():
        if not isinstance(items, list):
            raise ValueError("invalid_items")
        for tagged in items:
            if not isinstance(tagged, cbor2.CBORTag) or tagged.tag != 24:
                raise ValueError("invalid_item_tag")
            item = decode(tagged.value)
            if not isinstance(item, dict):
                raise ValueError("invalid_item")
            if ns == _NS and item.get("elementIdentifier") == _ELEMENT:
                value = item.get("elementValue")
                if isinstance(value, str) and len(value) == 2 and value.isascii() and value.isalpha():
                    count += 1
            else:
                report["unexpected_items_present"] = True
    report["requested_item_present"] = count == 1 and not report["requested_item_not_returned"]
    if count > 1:
        report["unexpected_items_present"] = True
    return report


def _characteristics(service):
    chars = {}
    for name, (uid, required) in _REQUIRED.items():
        matches = [c for c in service.characteristics if str(c.uuid).lower() == uid]
        if len(matches) != 1 or not required <= {str(p).lower() for p in matches[0].properties}:
            raise ValueError("gatt_profile_incomplete")
        chars[name] = matches[0]
    return chars


async def probe(raw: bytes, *, consent: bool, test_wallet: bool) -> dict[str, object]:
    report = {
        "source": "multipaz_test_wallet_probe",
        "ble_connected": False,
        "gatt_profile_matches": False,
        "notifications_subscribed": False,
        "attribute_request_sent": False,
        "encrypted_reply_authenticated": False,
        "device_response_recognized": False,
        "document_present": False,
        "requested_item_present": False,
        "requested_item_not_returned": False,
        "unexpected_items_present": False,
        "connection_closed": False,
        "verified_identity": False,
        "production_write_allowed": False,
        "status": "test_wallet_and_consent_required",
    }
    if consent is not True or test_wallet is not True:
        return report
    import cbor2
    from bleak import BleakClient

    client = None
    try:
        engagement = parse_engagement(raw)
        if engagement.service is None or not engagement.peripheral:
            report["status"] = "peripheral_mode_required"
            return report
        reader_public, cipher = _reader(raw)
        packet = cbor2.dumps({
            "eReaderKey": cbor2.CBORTag(24, reader_public),
            "data": cipher.seal(make_request()),
        })
        device = await _find_device(engagement, 15)
        if device is None:
            report["status"] = "advertisement_not_found"
            return report
        client = BleakClient(device, timeout=10)
        assembly = Assembly()
        loop = asyncio.get_running_loop()
        reply = loop.create_future()
        subscribed = []
        started = False
        ended = False
        chars = {}

        def on_state(_sender, data):
            nonlocal ended
            if bytes(data) == b"\x02":
                ended = True
                if not reply.done():
                    reply.set_result(("holder_ended", None))

        def on_data(_sender, data):
            if reply.done():
                return
            try:
                message = assembly.feed(bytes(data))
                if message is not None:
                    reply.set_result(("message", message))
            except ValueError:
                reply.set_result(("invalid_fragment", None))

        try:
            await asyncio.wait_for(client.connect(), 15)
            report["ble_connected"] = bool(client.is_connected)
            if not client.is_connected:
                report["status"] = "connection_not_established"
                return report
            service = client.services.get_service(str(engagement.service))
            if service is None:
                report["status"] = "gatt_service_not_found"
                return report
            chars = _characteristics(service)
            report["gatt_profile_matches"] = True
            for name, callback in (("state", on_state), ("server_to_client", on_data)):
                await asyncio.wait_for(client.start_notify(chars[name], callback), 5)
                subscribed.append(chars[name])
            report["notifications_subscribed"] = True
            await asyncio.wait_for(client.write_gatt_char(chars["state"], b"\x01", response=False), 5)
            started = True

            async def transmit():
                for frame in fragment(packet, capacity=20):
                    if ended or reply.done() or not client.is_connected:
                        raise ConnectionError("link_closed_during_request")
                    await client.write_gatt_char(chars["client_to_server"], frame, response=False)
                    await asyncio.sleep(0.035)

            await asyncio.wait_for(transmit(), 10)
            report["attribute_request_sent"] = True
            outcome, message = await asyncio.wait_for(reply, 45)
            if outcome != "message":
                report["status"] = outcome
                return report
            envelope = decode(message)
            if not isinstance(envelope, dict) or not isinstance(envelope.get("data"), bytes):
                report["status"] = "no_encrypted_response"
                return report
            plain = cipher.open(envelope["data"])
            report["encrypted_reply_authenticated"] = True
            report.update(inspect_response(plain))
            if report["unexpected_items_present"]:
                report["status"] = "unexpected_disclosure_not_used"
            elif report["requested_item_present"]:
                report["status"] = "test_attribute_observed_not_verified"
            else:
                report["status"] = "test_attribute_not_disclosed"
        finally:
            assembly.abort()
            if not reply.done():
                reply.cancel()
            if client.is_connected and started and not ended:
                try:
                    await asyncio.wait_for(client.write_gatt_char(chars["state"], b"\x02", response=False), 3)
                except Exception:
                    pass
            for char in reversed(subscribed):
                if client.is_connected:
                    try:
                        await asyncio.wait_for(client.stop_notify(char), 3)
                    except Exception:
                        pass
    except (TimeoutError, asyncio.TimeoutError):
        report["status"] = "probe_timeout"
    except Exception:
        report["status"] = "probe_failed"
    finally:
        if client is not None:
            if client.is_connected:
                try:
                    await asyncio.wait_for(client.disconnect(), 5)
                except Exception:
                    pass
            report["connection_closed"] = not client.is_connected
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Solo Multipaz TestApp con mDL ficticia.")
    parser.add_argument("--port", required=True)
    parser.add_argument("--test-wallet", action="store_true")
    parser.add_argument("--consent", action="store_true")
    args = parser.parse_args()
    if not args.test_wallet or not args.consent:
        parser.error("Requiere confirmación de billetera de pruebas y consentimiento.")
    try:
        print("Escanee QR de Multipaz TestApp con mDL ficticia. Autorice solo país emisor.", flush=True)
        report = asyncio.run(probe(capture_com(args.port), consent=True, test_wallet=True))
    except Exception:
        report = {"status": "capture_or_dependency_failed", "verified_identity": False}
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "test_attribute_observed_not_verified" else 2


if __name__ == "__main__":
    raise SystemExit(main())
