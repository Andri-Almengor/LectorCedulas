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


if __name__ == "__main__":
    unittest.main()
