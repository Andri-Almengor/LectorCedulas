"""Read-only local QR engagement and directed BLE advertisement checks.

Optional GATT service discovery only; no characteristic reads/writes,
attribute request, device ID output or raw QR persistence.
"""
from __future__ import annotations

import asyncio
import base64
import io
import re
import time
from dataclasses import dataclass, field
from uuid import UUID

MAX_QR = 32768


@dataclass(frozen=True)
class Engagement:
    peripheral: bool
    central: bool
    service: UUID | None = field(repr=False)

    def report(self) -> dict[str, object]:
        return {
            "qr_engagement_recognized": True,
            "holder_peripheral_announced": self.peripheral,
            "holder_central_announced": self.central,
            "directed_ble_service_available": self.service is not None,
            "verified_identity": False,
            "production_write_allowed": False,
        }


def parse_engagement(raw: bytes) -> Engagement:
    import cbor2

    if not isinstance(raw, bytes) or not 6 <= len(raw) <= MAX_QR:
        raise ValueError("invalid_qr_size")
    raw = raw.strip(b"\x00\r\n \t")
    if not raw.startswith(b"mdoc:"):
        raise ValueError("unsupported_qr_scheme")
    body = raw[5:]
    if not re.fullmatch(rb"[A-Za-z0-9_-]+={0,2}", body):
        raise ValueError("invalid_qr_encoding")
    try:
        decoded = base64.b64decode(body + b"=" * (-len(body) % 4), altchars=b"-_", validate=True)
        stream = io.BytesIO(decoded)
        root = cbor2.CBORDecoder(
            stream, allow_duplicate_keys=False, allow_indefinite=False, max_depth=16, read_size=1,
        ).decode()
        if stream.read(1):
            raise ValueError("trailing_cbor")
    except Exception:
        raise ValueError("invalid_engagement_encoding") from None
    if isinstance(root, dict):
        version, security, methods = root.get(0), root.get(1), root.get(2)
    elif isinstance(root, list) and len(root) in (3, 4):
        version, security, methods = root[:3]
    else:
        raise ValueError("unsupported_engagement_structure")
    if version != "1.0" or not isinstance(security, list) or len(security) != 2:
        raise ValueError("unsupported_engagement_version")
    key = security[1]
    if (type(security[0]) is not int or security[0] != 1
            or not isinstance(key, cbor2.CBORTag) or key.tag != 24
            or not isinstance(key.value, bytes) or not 1 <= len(key.value) <= 512):
        raise ValueError("unsupported_engagement_security")
    if not isinstance(methods, list) or not 1 <= len(methods) <= 16:
        raise ValueError("missing_retrieval_methods")
    peripheral = central = False
    services: set[UUID] = set()
    for method in methods:
        if not isinstance(method, list) or len(method) != 3:
            continue
        kind, version, options = method
        if type(kind) is not int or kind != 2 or type(version) is not int or version != 1:
            continue
        if not isinstance(options, dict):
            continue
        peripheral |= options.get(0) is True
        central |= options.get(1) is True
        candidate = options.get(10)
        if options.get(0) is True and isinstance(candidate, bytes) and len(candidate) == 16:
            services.add(UUID(bytes=candidate))
    if len(services) > 1:
        raise ValueError("ambiguous_ble_service")
    return Engagement(peripheral, central, next(iter(services), None))


def capture_com(port: str, baudrate: int = 9600, timeout: float = 25.0) -> bytes:
    import serial

    if not re.fullmatch(r"COM[1-9][0-9]{0,2}", port.upper()):
        raise ValueError("invalid_com_port")
    if baudrate not in (9600, 19200, 38400, 57600, 115200) or not 1 <= timeout <= 60:
        raise ValueError("invalid_capture_settings")
    end = time.monotonic() + timeout
    received = bytearray()
    last = None
    with serial.Serial(port.upper(), baudrate, timeout=0.1) as reader:
        while time.monotonic() < end:
            chunk = reader.read(min(reader.in_waiting or 1, 1024))
            now = time.monotonic()
            if chunk:
                received.extend(chunk)
                last = now
                if len(received) > MAX_QR:
                    raise ValueError("qr_too_large")
            elif received and last is not None and now - last >= 0.5:
                return bytes(received)
    raise TimeoutError("capture_timeout")


async def _find_device(engagement: Engagement, seconds: float):
    from bleak import BleakScanner

    if engagement.service is None:
        raise ValueError("directed_service_unavailable")
    if not 3 <= seconds <= 30:
        raise ValueError("invalid_ble_timeout")
    found = asyncio.Event()
    target = str(engagement.service).lower()
    selected = []

    def detected(device, advertisement):
        if not selected and any(str(uid).lower() == target for uid in (advertisement.service_uuids or [])):
            selected.append(device)
            found.set()

    async with BleakScanner(detection_callback=detected, service_uuids=[target]):
        try:
            await asyncio.wait_for(found.wait(), timeout=seconds)
        except (TimeoutError, asyncio.TimeoutError):
            return None
    return selected[0]


async def observe_service(engagement: Engagement, seconds: float = 15.0) -> bool:
    return await _find_device(engagement, seconds) is not None


# ISO 18013-5: holder peripheral/server role, reader central/client role.
_GATT_SUFFIX = "-a123-48ce-896b-4c76973373e6"
_REQUIRED = {
    "state": ("00000001" + _GATT_SUFFIX, {"notify", "write-without-response"}),
    "client_to_server": ("00000002" + _GATT_SUFFIX, {"write-without-response"}),
    "server_to_client": ("00000003" + _GATT_SUFFIX, {"notify"}),
}


async def inspect_gatt(engagement: Engagement, *, consent: bool, seconds: float = 15.0) -> dict[str, object]:
    """Connect once and inspect service metadata, without requesting values."""
    report: dict[str, object] = {
        **engagement.report(),
        "directed_ble_advertisement_observed": False,
        "ble_connected": False,
        "gatt_service_found": False,
        **{name + "_properties_match": False for name in _REQUIRED},
        "gatt_profile_matches": False,
        "connection_closed": False,
        "attribute_request_sent": False,
        "status": "consent_required",
    }
    if consent is not True:
        return report
    if engagement.service is None or not engagement.peripheral:
        report["status"] = "holder_peripheral_service_unavailable"
        return report
    try:
        from bleak import BleakClient

        device = await _find_device(engagement, seconds)
        if device is None:
            report["status"] = "advertisement_not_found"
            return report
        report["directed_ble_advertisement_observed"] = True
        client = BleakClient(device, timeout=10.0)

        async def discover():
            async with client:
                report["ble_connected"] = bool(client.is_connected)
                if not client.is_connected:
                    report["status"] = "connection_not_established"
                    return report
                service = client.services.get_service(str(engagement.service))
                if service is None:
                    report["status"] = "gatt_service_not_found"
                    return report
                report["gatt_service_found"] = True
                chars = {}
                for char in service.characteristics:
                    chars.setdefault(str(char.uuid).lower(), []).append(char)
                for name, (uid, required) in _REQUIRED.items():
                    matches = chars.get(uid, [])
                    if len(matches) == 1:
                        properties = {str(p).lower() for p in matches[0].properties}
                        report[name + "_properties_match"] = required <= properties
                report["gatt_profile_matches"] = all(
                    report[name + "_properties_match"] is True for name in _REQUIRED
                )
                report["status"] = ("gatt_profile_detected" if report["gatt_profile_matches"]
                                    else "gatt_profile_incomplete")
        try:
            await asyncio.wait_for(discover(), timeout=15.0)
        finally:
            if client.is_connected:
                try:
                    await asyncio.wait_for(client.disconnect(), timeout=5.0)
                except Exception:
                    pass
            report["connection_closed"] = not client.is_connected
    except ImportError:
        report["status"] = "optional_ble_dependency_missing"
    except (TimeoutError, asyncio.TimeoutError):
        report["status"] = "gatt_timeout"
    except Exception:
        report["status"] = "gatt_discovery_failed"
    return report
