# QA25: Java reference comparison (synthetic vectors only)

The APK inventory supplied by the integrator found public class names in
COSE, com.upokecenter.cbor and org.bouncycastle. This is consistent with
COSE-JAVA; the exact APK version and protocol call sites are unknown.
We use the published Maven Central artifact 1.1.0 as a historical reference,
not a claim of matching the TSE application version. Its transitive CBOR
and Bouncy Castle dependencies are historical and not approved for production.
Use this isolated test module exclusively for fixed public test data.
Do not feed it APKs, real credentials, session keys or captured responses.
No changes to the Python reader or consent checks.

Six tests compare the QA22 ISO/IEC 18013-5:2021 Annex D known-answer
vector: ECDH (BC), HKDF (BC), MAC_structure (PeterO CBOR), COSE verification,
COSE generation, and rejection of altered synthetic data.
The vector originates in Multipaz TestVectors.kt, AOSP copyright 2022,
Apache-2.0, blob 91af0ce314b8e37a008b3463049c048e3130deb9; see QA22_ISO_AUDIT.md.
Source: https://github.com/openwallet-foundation/multipaz/blob/main/multipaz/src/commonTest/kotlin/org/multipaz/mdoc/TestVectors.kt
Library: https://github.com/cose-wg/COSE-JAVA
Artifact: https://central.sonatype.com/artifact/com.augustcellars.cose/cose-java/1.1.0

Run from the LectorCedulas root:
```cmd
mvn -f tools/idc_diagnostic/java_reference/pom.xml test
```
Expected: Tests run: 6, Failures: 0, Errors: 0; BUILD SUCCESS.
First run needs Maven Central access; no phone, COM5 or APK.
These tests have not been executed by the author in this environment.
They cannot establish real IDC MAC compatibility or issuer trust.
Continue to seek official IACA and authorized presentation requirements.

## QA25.1 — QR synthetic comparison
QA25 confirmed by operator: 6 Java tests passed. New fixed synthetic QR vector,
independently calculated with explicit CBOR framing and Python cryptography.
Three Java and three Python tests cover QR handover null, exact session bytes,
SKReader/SKDevice, EMacKey with a distinct static key, and MAC binding. This
is a locally constructed vector, not an additional official ISO Annex D vector.
No real credentials, no BLE, no changes to runtime. Java and Python new tests
not yet run by author. Use only the fixed public test keys.

```cmd
mvn -f tools/idc_diagnostic/java_reference/pom.xml clean test
py -m pytest tests/unit/test_idc_qr_session_reference.py -q
```
Expected: 9 Java tests and 3 Python tests. No change to identity trust policy.
