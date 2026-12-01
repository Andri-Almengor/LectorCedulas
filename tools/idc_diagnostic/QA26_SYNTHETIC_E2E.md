# QA26 — synthetic end-to-end laboratory

QA25.1: operator confirmed 96 accumulated Python tests and 9 Java tests.
QA26 composes existing request, AES-GCM, issuer chain, signed-item digest
and device signature prechecks into a **test-only** simulated workflow.
Uses a local synthetic holder and test-only envelope preserving original
item bytes; this is not the ISO DeviceResponse wire parser. The fixed QR
transport fixture and artificial DeviceSignature transcript are distinct
test fixtures, so this does not prove end-to-end binding of real QR sessions
to actual DeviceAuth. Consent is simulated locally, not real ReaderAuth.
Uses ES256 DeviceSignature, not the unresolved IDC DeviceMac.
No production code, no live data, no BLE, no persistence, no final approval.

12 tests: valid workflow, denied consent, 9 rejection scenarios, replay.
Run from repository root:
```cmd
py -m pytest tests/unit/test_idc_synthetic_e2e.py -q
```
Expected 12 passed. Then repeat the prior 96-test selection plus
tests/unit/test_idc_synthetic_e2e.py (108 expected). Tests not executed by
author in current environment. Official root and authorized presentation
requirements remain outstanding. No merge into main.

## QA26.1 — fixture isolation
Operator reported 11 passed, 1 failed (wrong_root). The fixed QR fixture
patched ec.generate_private_key for the whole test, so both CA certificates
used the same test scalar. Limit the patch to prepare_reader_session;
assert distinct CA public keys and explicit chain rejection before checking
other flags. No runtime verifier or trust policy changes. Rerun required.
