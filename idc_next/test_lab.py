import base64
import unittest
from datetime import date
from unittest.mock import patch
from uuid import UUID

from core import DemoIdentity, DemoSession, State, official_readiness
from hardware import parse_engagement

try:
    import cbor2
except ImportError:
    cbor2 = None


class DemoTests(unittest.TestCase):
    def test_consent_and_clear(self):
        s = DemoSession()
        s.start()
        self.assertEqual(s.report()["fields"], {})
        s.decide(True)
        report = s.report()
        self.assertEqual(report["fields"]["Cedula"], "DEMO-001")
        self.assertFalse(report["verified_identity"])
        self.assertFalse(report["production_write_allowed"])
        s.reset()
        self.assertEqual(s.report()["fields"], {})

    def test_denial(self):
        s = DemoSession()
        s.start()
        s.decide(False)
        self.assertEqual(s.state, State.DENIED)
        self.assertFalse(s.report()["fields"])

    def test_timeout_exact_boundary(self):
        now = [0.0]
        s = DemoSession(clock=lambda: now[0])
        s.start()
        now[0] = 29.99
        self.assertEqual(s.report()["state"], State.CONSENT.value)
        now[0] = 30.0
        with self.assertRaises(RuntimeError):
            s.decide(True)
        self.assertEqual(s.state, State.EXPIRED)
        self.assertFalse(s.fields)

    def test_duplicate_start_and_replay(self):
        s = DemoSession()
        s.start()
        with self.assertRaises(RuntimeError):
            s.start()
        s.decide(True)
        with self.assertRaises(RuntimeError):
            s.decide(True)

    def test_age_boundary(self):
        demo = DemoIdentity(nacimiento=date(2008, 12, 15))
        self.assertEqual(demo.fields(date(2026, 12, 14))["Mayor de edad"], "No")
        self.assertEqual(demo.fields(date(2026, 12, 15))["Mayor de edad"], "Sí")

    def test_readiness_never_approves(self):
        report = official_readiness()
        self.assertFalse(report["direct_idc_reading_available"])
        self.assertFalse(report["production_write_allowed"])

    def test_demo_has_no_hardware_dependency(self):
        with patch.dict("sys.modules", {"serial": None, "bleak": None, "cbor2": None}):
            s = DemoSession()
            s.start()
            s.decide(True)
            self.assertEqual(s.state, State.COMPLETE)


@unittest.skipIf(cbor2 is None, "Install requirements-hardware.txt")
class EngagementTests(unittest.TestCase):
    def fixture(self, *, options=None, trailing=b"", version="1.0"):
        if options is None:
            options = {0: True, 1: False, 10: UUID(int=1).bytes}
        # Only a shape fixture, not a credential or usable public key.
        raw = cbor2.dumps({0: version, 1: [1, cbor2.CBORTag(24, b"test-key")],
                           2: [[2, 1, options]]}) + trailing
        return b"mdoc:" + base64.urlsafe_b64encode(raw).rstrip(b"=")

    def test_directed_service(self):
        e = parse_engagement(self.fixture())
        self.assertTrue(e.peripheral)
        self.assertEqual(e.service, UUID(int=1))
        self.assertTrue(e.report()["directed_ble_service_available"])
        self.assertNotIn(str(e.service), repr(e.report()))

    def test_central_only_not_directly_observable(self):
        e = parse_engagement(self.fixture(options={0: False, 1: True, 11: UUID(int=2).bytes}))
        self.assertTrue(e.central)
        self.assertIsNone(e.service)

    def test_reject_bad_scheme(self):
        with self.assertRaises(ValueError):
            parse_engagement(b"https://example.invalid")

    def test_reject_trailing_bytes(self):
        with self.assertRaises(ValueError):
            parse_engagement(self.fixture(trailing=b"\x00"))

    def test_reject_unknown_version(self):
        with self.assertRaises(ValueError):
            parse_engagement(self.fixture(version="9.0"))

    def test_reject_oversize(self):
        with self.assertRaises(ValueError):
            parse_engagement(b"mdoc:" + b"A" * 32768)

    def test_no_uuid_output(self):
        e = parse_engagement(self.fixture())
        self.assertNotIn(str(e.service), repr(e))
        self.assertFalse(e.report()["verified_identity"])


class GattTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from hardware import Engagement, _REQUIRED

        self.engagement = Engagement(True, False, UUID(int=1))
        self.device = SimpleNamespace(name="PRIVATE_TEST_NAME")
        self.service = SimpleNamespace(characteristics=[
            SimpleNamespace(uuid=uid, properties=list(properties))
            for uid, properties in _REQUIRED.values()
        ])
        self.client = SimpleNamespace(
            is_connected=False,
            services=SimpleNamespace(get_service=lambda _: self.service),
        )
        self.client.read_gatt_char = AsyncMock(side_effect=AssertionError("forbidden read"))
        self.client.write_gatt_char = AsyncMock(side_effect=AssertionError("forbidden write"))
        self.client.start_notify = AsyncMock(side_effect=AssertionError("forbidden subscribe"))

        owner = self

        class Client:
            def __init__(self, device, timeout):
                assert device is owner.device
                self.services = owner.client.services
                self.is_connected = False
                self.disconnect = AsyncMock(side_effect=self._close)

            async def _close(self):
                self.is_connected = False

            async def __aenter__(self):
                self.is_connected = True
                return self

            async def __aexit__(self, *_args):
                self.is_connected = False

        self.bleak = SimpleNamespace(BleakClient=Client)

    async def run_probe(self, consent=True, found=True):
        from unittest.mock import AsyncMock
        from hardware import inspect_gatt

        finder = AsyncMock(return_value=self.device if found else None)
        with patch.dict("sys.modules", {"bleak": self.bleak}), patch("hardware._find_device", finder):
            report = await inspect_gatt(self.engagement, consent=consent)
        if not consent:
            finder.assert_not_awaited()
        return report

    async def test_consent_required_before_scan(self):
        report = await self.run_probe(consent=False)
        self.assertEqual(report["status"], "consent_required")
        self.assertFalse(report["ble_connected"])

    async def test_profile_discovery(self):
        report = await self.run_probe()
        self.assertEqual(report["status"], "gatt_profile_detected")
        self.assertTrue(report["gatt_profile_matches"])
        self.assertTrue(report["connection_closed"])
        self.assertFalse(report["attribute_request_sent"])
        self.assertFalse(report["verified_identity"])
        self.assertNotIn("PRIVATE_TEST_NAME", repr(report))
        self.assertNotIn(str(self.engagement.service), repr(report))

    async def test_no_advertisement(self):
        report = await self.run_probe(found=False)
        self.assertEqual(report["status"], "advertisement_not_found")
        self.assertFalse(report["ble_connected"])

    async def test_missing_service(self):
        self.service = None
        report = await self.run_probe()
        self.assertEqual(report["status"], "gatt_service_not_found")
        self.assertTrue(report["connection_closed"])

    async def test_missing_property(self):
        self.service.characteristics[0].properties = ["notify"]
        report = await self.run_probe()
        self.assertEqual(report["status"], "gatt_profile_incomplete")
        self.assertFalse(report["state_properties_match"])
        self.assertFalse(report["gatt_profile_matches"])
        self.assertTrue(report["connection_closed"])

    async def test_duplicate_characteristic(self):
        self.service.characteristics.append(self.service.characteristics[0])
        report = await self.run_probe()
        self.assertFalse(report["gatt_profile_matches"])
        self.assertTrue(report["connection_closed"])


class CryptoTests(unittest.TestCase):
    def setUp(self):
        try:
            import session_crypto
        except ImportError:
            self.skipTest("Install requirements-hardware.txt")
        self.crypto = session_crypto

    def test_local_preflight(self):
        _, _, raw = self.crypto._fixture()
        report = self.crypto.local_preflight(raw)
        self.assertTrue(report["ephemeral_key_valid"])
        self.assertTrue(report["session_keys_derived_locally"])
        self.assertFalse(report["attribute_request_sent"])
        self.assertFalse(report["verified_identity"])
        self.assertNotIn(raw.decode(), repr(report))

    def test_simulated_exchange(self):
        report = self.crypto.simulate_exchange(consent=True)
        self.assertTrue(report["request_authenticated"])
        self.assertTrue(report["response_authenticated"])
        self.assertTrue(report["simulated_disclosure"])
        self.assertFalse(report["real_attributes_received"])
        self.assertFalse(report["production_write_allowed"])

    def test_simulated_denial(self):
        report = self.crypto.simulate_exchange(consent=False)
        self.assertTrue(report["response_authenticated"])
        self.assertFalse(report["simulated_disclosure"])
        self.assertEqual(report["status"], "synthetic_disclosure_denied")

    def peers(self):
        key, engagement, raw = self.crypto._fixture()
        encoded, reader = self.crypto._reader(raw)
        return reader, self.crypto._holder(key, engagement, encoded)

    def test_separate_directional_keys_and_nonces(self):
        reader, holder = self.peers()
        self.assertNotEqual(reader._send_key, reader._receive_key)
        self.assertEqual(reader._send_key, holder._receive_key)
        self.assertEqual(reader._receive_key, holder._send_key)
        self.assertEqual(reader._nonce(True), bytes(11) + b"\x01")
        self.assertEqual(holder._nonce(True), bytes(7) + b"\x01" + bytes(3) + b"\x01")

    def test_replay_blocked(self):
        reader, holder = self.peers()
        packet = reader.seal(b"fixture")
        self.assertEqual(holder.open(packet), b"fixture")
        with self.assertRaises(ValueError):
            holder.open(packet)
        with self.assertRaises(ValueError):
            reader.seal(b"second")

    def test_tampering_consumes_session(self):
        from cryptography.exceptions import InvalidTag
        reader, holder = self.peers()
        packet = reader.seal(b"fixture")
        bad = packet[:-1] + bytes([packet[-1] ^ 1])
        with self.assertRaises(InvalidTag):
            holder.open(bad)
        with self.assertRaises(ValueError):
            holder.open(packet)

    def test_separate_sessions_not_interchangeable(self):
        from cryptography.exceptions import InvalidTag
        reader, _ = self.peers()
        _, another_holder = self.peers()
        with self.assertRaises(InvalidTag):
            another_holder.open(reader.seal(b"fixture"))

    def test_invalid_public_point_rejected(self):
        import cbor2
        raw = cbor2.dumps({1: 2, -1: 1, -2: bytes(32), -3: bytes(32)})
        with self.assertRaises(ValueError):
            self.crypto._public_key(raw)

    def test_private_key_field_rejected(self):
        import cbor2
        key, _, _ = self.crypto._fixture()
        data = self.crypto.decode(self.crypto._public_bytes(key.public_key()))
        data[-4] = bytes(32)
        with self.assertRaises(ValueError):
            self.crypto._public_key(cbor2.dumps(data))

    def test_ephemeral_reader_keys_are_fresh(self):
        _, _, raw = self.crypto._fixture()
        first, _ = self.crypto._reader(raw)
        second, _ = self.crypto._reader(raw)
        self.assertNotEqual(first, second)


class FragmentTests(unittest.TestCase):
    def test_single_and_exact_boundary(self):
        from fragment_transport import fragment
        self.assertEqual(fragment(b"x" * 19), (b"\x00" + b"x" * 19,))
        self.assertEqual(fragment(b"x" * 20), (b"\x01" + b"x" * 19, b"\x00x"))

    def test_round_trip_multiple_sizes(self):
        from fragment_transport import Assembly, fragment
        for capacity in (2, 20, 185, 512):
            for size in (1, 19, 20, 255, 1024):
                data = bytes(i % 256 for i in range(size))
                frames = fragment(data, capacity=capacity)
                receiver = Assembly()
                for frame in frames[:-1]:
                    self.assertIsNone(receiver.feed(frame))
                self.assertEqual(receiver.feed(frames[-1]), data)

    def test_bad_capacity_and_empty_message(self):
        from fragment_transport import fragment
        for capacity in (True, 1, 513):
            with self.assertRaises(ValueError):
                fragment(b"x", capacity=capacity)
        with self.assertRaises(ValueError):
            fragment(b"")

    def test_malformed_frame_invalidates_assembly(self):
        from fragment_transport import Assembly
        for frame in (b"", b"\x00", b"\x02x", b"\x00" + b"x" * 512):
            receiver = Assembly()
            with self.assertRaises(ValueError):
                receiver.feed(frame)
            with self.assertRaises(ValueError):
                receiver.feed(b"\x00x")

    def test_limit_rejects_partial_message(self):
        from fragment_transport import Assembly
        receiver = Assembly(limit=3)
        self.assertIsNone(receiver.feed(b"\x01ab"))
        with self.assertRaises(ValueError):
            receiver.feed(b"\x00cd")

    def test_extra_fragment_after_final_rejected(self):
        from fragment_transport import Assembly
        receiver = Assembly()
        self.assertEqual(receiver.feed(b"\x00x"), b"x")
        with self.assertRaises(ValueError):
            receiver.feed(b"\x00y")


class FragmentExchangeTests(unittest.IsolatedAsyncioTestCase):
    async def test_incomplete_message_times_out(self):
        import asyncio
        from fragment_transport import receive
        queue = asyncio.Queue()
        queue.put_nowait(b"\x01partial")
        with self.assertRaises((TimeoutError, asyncio.TimeoutError)):
            await receive(queue, timeout=0.01)

    async def test_closed_link_aborts(self):
        import asyncio
        from fragment_transport import receive
        queue = asyncio.Queue()
        queue.put_nowait(b"\x01partial")
        queue.put_nowait(None)
        with self.assertRaises(ConnectionError):
            await receive(queue)

    async def test_fragmented_crypto_exchange(self):
        from fragment_transport import simulate_fragmented_exchange
        try:
            import session_crypto  # noqa: F401
        except ImportError:
            self.skipTest("Install requirements-hardware.txt")
        report = await simulate_fragmented_exchange(consent=True)
        self.assertGreater(report["request_fragments"], 1)
        self.assertGreater(report["response_fragments"], 1)
        self.assertTrue(report["request_authenticated"])
        self.assertTrue(report["response_authenticated"])
        self.assertFalse(report["physical_ble_exchange"])
        self.assertFalse(report["verified_identity"])
        self.assertFalse(report["production_write_allowed"])

    async def test_fragmented_denial(self):
        from fragment_transport import simulate_fragmented_exchange
        try:
            import session_crypto  # noqa: F401
        except ImportError:
            self.skipTest("Install requirements-hardware.txt")
        report = await simulate_fragmented_exchange(consent=False)
        self.assertTrue(report["response_authenticated"])
        self.assertFalse(report["simulated_disclosure"])
        self.assertFalse(report["real_attributes_received"])
        self.assertEqual(report["status"], "fragmented_disclosure_denied")


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        try:
            import session_crypto  # noqa: F401
        except ImportError:
            self.skipTest("Install requirements-hardware.txt")

    def test_published_reference_keys(self):
        from reference_vectors import check_reference
        report = check_reference()
        self.assertEqual(report["status"], "reference_vector_ok")
        for field in ("transcript_fixture_intact", "ecdh_matches_reference",
                      "sk_reader_matches_reference", "sk_device_matches_reference",
                      "both_roles_match_reference"):
            self.assertTrue(report[field], field)
        self.assertFalse(report["verified_identity"])

    def test_transcript_change_changes_both_keys(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        from reference_vectors import (
            _DEVICE_TEST_SCALAR, _READER_TEST_SCALAR, _TRANSCRIPT,
            _EXPECTED_READER, _EXPECTED_DEVICE,
        )
        from session_crypto import _derive
        reader = ec.derive_private_key(_READER_TEST_SCALAR, ec.SECP256R1())
        device = ec.derive_private_key(_DEVICE_TEST_SCALAR, ec.SECP256R1())
        changed = _TRANSCRIPT[:-1] + bytes([_TRANSCRIPT[-1] ^ 1])
        keys = _derive(reader, device.public_key(), changed)
        self.assertNotEqual(keys[0], _EXPECTED_READER)
        self.assertNotEqual(keys[1], _EXPECTED_DEVICE)

    def test_qr_transcript_exact_cbor_bytes(self):
        from session_crypto import _transcript
        # Independently specified CBOR shape: tag24(bstr(array of 3)),
        # two tagged bstr values followed by null. Fictional short input.
        self.assertEqual(_transcript(b"a", b"b"), bytes.fromhex("d8184a83d8184161d8184162f6"))

    def test_reference_failure_is_not_success(self):
        from reference_vectors import check_reference
        with patch("reference_vectors._EXPECTED_READER", bytes(32)):
            report = check_reference()
        self.assertEqual(report["status"], "reference_vector_failed")
        self.assertFalse(report["sk_reader_matches_reference"])
        self.assertFalse(report["production_write_allowed"])


class MultipazProbeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        try:
            import multipaz_probe
        except ImportError:
            self.skipTest("Install requirements-hardware.txt")
        self.probe = multipaz_probe

    def response(self, *, denied=False, unexpected=False):
        doc = {"docType": self.probe._DOC}
        if denied:
            doc["errors"] = {self.probe._NS: {self.probe._ELEMENT: 0}}
        else:
            items = [cbor2.CBORTag(24, cbor2.dumps({
                "elementIdentifier": self.probe._ELEMENT, "elementValue": "ZZ",
            }))]
            if unexpected:
                items.append(cbor2.CBORTag(24, cbor2.dumps({
                    "elementIdentifier": "family_name", "elementValue": "PRIVATE_TEST_SENTINEL",
                })))
            doc["issuerSigned"] = {"nameSpaces": {self.probe._NS: items}}
        return cbor2.dumps({"version": "1.0", "status": 0, "documents": [doc]})

    async def test_request_only_one_nonretained_attribute(self):
        from session_crypto import decode
        request = decode(self.probe.make_request())
        items = decode(request["docRequests"][0]["itemsRequest"].value)
        self.assertEqual(items, {"docType": self.probe._DOC,
                                 "nameSpaces": {self.probe._NS: {"issuing_country": False}}})

    async def test_response_only_categorical(self):
        report = self.probe.inspect_response(self.response())
        self.assertTrue(report["requested_item_present"])
        self.assertNotIn("ZZ", repr(report))

    async def test_denied_disclosure(self):
        report = self.probe.inspect_response(self.response(denied=True))
        self.assertTrue(report["requested_item_not_returned"])
        self.assertFalse(report["requested_item_present"])

    async def test_unexpected_attribute_not_exposed(self):
        report = self.probe.inspect_response(self.response(unexpected=True))
        self.assertTrue(report["unexpected_items_present"])
        self.assertNotIn("PRIVATE_TEST_SENTINEL", repr(report))

    async def test_requires_test_wallet_and_consent(self):
        from unittest.mock import AsyncMock
        with patch("multipaz_probe._find_device", new_callable=AsyncMock) as finder:
            for consent, wallet in ((False, True), (True, False)):
                report = await self.probe.probe(b"invalid", consent=consent, test_wallet=wallet)
                self.assertFalse(report["attribute_request_sent"])
            finder.assert_not_awaited()

    async def test_full_mock_gatt_exchange(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from fragment_transport import Assembly, fragment
        from hardware import _REQUIRED
        from session_crypto import _fixture, _holder, decode

        key, engagement, raw = _fixture()
        owner = self
        callbacks = {}
        assembly = Assembly()
        chars = {name: SimpleNamespace(uuid=uid, properties=list(properties))
                 for name, (uid, properties) in _REQUIRED.items()}
        states = []

        class Client:
            def __init__(self, _device, timeout):
                self.is_connected = False
                self.services = SimpleNamespace(get_service=lambda _: SimpleNamespace(
                    characteristics=list(chars.values())))

            async def connect(self):
                self.is_connected = True

            async def disconnect(self):
                self.is_connected = False

            async def start_notify(self, char, callback):
                callbacks[char.uuid] = callback

            async def stop_notify(self, char):
                callbacks.pop(char.uuid)

            async def write_gatt_char(self, char, data, response=False):
                if char is chars["state"]:
                    states.append(data)
                    return
                packet = assembly.feed(data)
                if packet is None:
                    return
                env = decode(packet)
                holder = _holder(key, engagement, env["eReaderKey"].value)
                owner.assertEqual(holder.open(env["data"]), owner.probe.make_request())
                result = cbor2.dumps({"data": holder.seal(owner.response())})
                rx = chars["server_to_client"]
                for frame in fragment(result):
                    callbacks[rx.uuid](rx, bytearray(frame))

        with patch.dict("sys.modules", {"bleak": SimpleNamespace(BleakClient=Client)}), patch(
            "multipaz_probe._find_device", AsyncMock(return_value=object())
        ):
            report = await self.probe.probe(raw, consent=True, test_wallet=True)
        self.assertEqual(report["status"], "test_attribute_observed_not_verified")
        self.assertTrue(report["encrypted_reply_authenticated"])
        self.assertTrue(report["connection_closed"])
        self.assertFalse(report["production_write_allowed"])
        self.assertEqual(states, [b"\x01", b"\x02"])
        self.assertEqual(callbacks, {})


if __name__ == "__main__":
    unittest.main()
