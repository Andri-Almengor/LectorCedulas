package local.idc.lab;

import COSE.Attribute;
import COSE.HeaderKeys;
import COSE.MAC0Message;
import COSE.Message;
import COSE.MessageTag;
import com.upokecenter.cbor.CBORObject;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HexFormat;
import org.bouncycastle.asn1.x9.ECNamedCurveTable;
import org.bouncycastle.crypto.agreement.ECDHBasicAgreement;
import org.bouncycastle.crypto.digests.SHA256Digest;
import org.bouncycastle.crypto.generators.HKDFBytesGenerator;
import org.bouncycastle.crypto.params.ECDomainParameters;
import org.bouncycastle.crypto.params.ECPrivateKeyParameters;
import org.bouncycastle.crypto.params.ECPublicKeyParameters;
import org.bouncycastle.crypto.params.HKDFParameters;
import org.bouncycastle.util.BigIntegers;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Public synthetic Annex D vector reused from QA22.
 * AOSP 2022 / Apache-2.0 vector attribution: see QA22 and README.
 * No real inputs, BLE, credentials, file import or identity decision.
 */
public class AnnexDReferenceTest {
    static byte[] hex(String value) {
        return HexFormat.of().parseHex(value);
    }

    static final byte[] TRANSCRIPT = hex(
        "d81859024183d8185858a20063312e30018201d818584ba4010220012158205a88d182bce5f42efa" +
        "59943f33359d2e8a968ff289d93e5fa444b624343167fe225820b16e8cf858ddc7690407ba61d4c3" +
        "38237a8cfcf3de6aa672fc60a557aa32fc67d818584ba40102200121582060e3392385041f514030" +
        "51f2415531cb56dd3f999c71687013aac6768bc8187e225820e58deb8fdbe907f7dd5368245551a3" +
        "4796f7d2215c440c339bb0f7b67beccdfa8258c391020f487315d10209616301013001046d646f63" +
        "1a200c016170706c69636174696f6e2f766e642e626c7565746f6f74682e6c652e6f6f6230081b28" +
        "128b37282801021c015c1e580469736f2e6f72673a31383031333a646576696365656e676167656d" +
        "656e746d646f63a20063312e30018201d818584ba4010220012158205a88d182bce5f42efa59943f" +
        "33359d2e8a968ff289d93e5fa444b624343167fe225820b16e8cf858ddc7690407ba61d4c338237a" +
        "8cfcf3de6aa672fc60a557aa32fc6758cd9102254872159102026372010211020461630101300011" +
        "0206616301036e6663005102046163010157001a201e016170706c69636174696f6e2f766e642e62" +
        "6c7565746f6f74682e6c652e6f6f6230081b28078080bf2801021c021107c832fff6d26fa0beb34d" +
        "fcd555d4823a1c11010369736f2e6f72673a31383031333a6e66636e6663015a172b016170706c69" +
        "636174696f6e2f766e642e7766612e6e616e57030101032302001324fec9a70b97ac9684a4e32617" +
        "6ef5b981c5e8533e5f00298cfccbc35e700a6b020414");
    static final byte[] READER_D = hex(
        "de3b4b9e5f72dd9b58406ae3091434da48a6f9fd010d88fcb0958e2cebec947c");
    static final byte[] DEVICE_X = hex(
        "96313d6c63e24e3372742bfdb1a33ba2c897dcd68ab8c753e4fbd48dca6b7f9a");
    static final byte[] DEVICE_Y = hex(
        "1fb3269edd418857de1b39a4e4a44b92fa484caa722c228288f01d0c03a2c3d6");
    static final byte[] EXPECTED_SHARED = hex(
        "78d98a86fbbb82895874bfafcc161ba69f9b77662172c74b3b0d4643276cf991");
    static final byte[] EXPECTED_EMAC = hex(
        "dc2b9566fdaaae3c06baa40993cd0451aeba15e7677ef5305f6531f3533c35dd");
    static final byte[] EXPECTED_MAC = hex(
        "e99521a85ad7891b806a07f8b5388a332d92c189a7bf293ee1f543405ae6824d");

    static byte[] payload() {
        // Known public fixture, with the exact original transcript bytes.
        byte[] prefix = hex("d818590271847444657669636541757468656e7469636174696f6e");
        byte[] tail = hex("756f72672e69736f2e31383031332e352e312e6d444cd81841a0");
        byte[] out = new byte[prefix.length + TRANSCRIPT.length - 5 + tail.length];
        System.arraycopy(prefix, 0, out, 0, prefix.length);
        System.arraycopy(TRANSCRIPT, 5, out, prefix.length, TRANSCRIPT.length - 5);
        System.arraycopy(tail, 0, out, prefix.length + TRANSCRIPT.length - 5, tail.length);
        return out;
    }

    static byte[] shared() {
        var params = ECNamedCurveTable.getByName("secp256r1");
        var domain = new ECDomainParameters(params.getCurve(), params.getG(), params.getN(), params.getH());
        var point = params.getCurve().validatePoint(new BigInteger(1, DEVICE_X), new BigInteger(1, DEVICE_Y));
        var agreement = new ECDHBasicAgreement();
        agreement.init(new ECPrivateKeyParameters(new BigInteger(1, READER_D), domain));
        return BigIntegers.asUnsignedByteArray(32,
            agreement.calculateAgreement(new ECPublicKeyParameters(point, domain)));
    }

    static byte[] emac() throws Exception {
        var hkdf = new HKDFBytesGenerator(new SHA256Digest());
        hkdf.init(new HKDFParameters(shared(),
            MessageDigest.getInstance("SHA-256").digest(TRANSCRIPT),
            "EMacKey".getBytes(StandardCharsets.US_ASCII)));
        byte[] key = new byte[32];
        hkdf.generateBytes(key, 0, key.length);
        return key;
    }

    static MAC0Message publishedMac() throws Exception {
        var arr = CBORObject.NewArray();
        arr.Add(CBORObject.FromObject(hex("a10105")));
        arr.Add(CBORObject.NewMap());
        arr.Add(CBORObject.Null);
        arr.Add(CBORObject.FromObject(EXPECTED_MAC));
        var mac = (MAC0Message) Message.DecodeFromBytes(arr.EncodeToBytes(), MessageTag.MAC0);
        mac.SetContent(payload());
        return mac;
    }

    @Test public void ecdhMatchesAnnexD() {
        assertArrayEquals(EXPECTED_SHARED, shared());
    }

    @Test public void hkdfMatchesAnnexD() throws Exception {
        assertArrayEquals(EXPECTED_EMAC, emac());
    }

    @Test public void cborMacStructureMatchesExpectedBytes() {
        var arr = CBORObject.NewArray();
        arr.Add(CBORObject.FromObject("MAC0"));
        arr.Add(CBORObject.FromObject(hex("a10105")));
        arr.Add(CBORObject.FromObject(new byte[0]));
        arr.Add(CBORObject.FromObject(payload()));
        byte[] prefix = hex("84644d41433043a1010540590276");
        byte[] expected = Arrays.copyOf(prefix, prefix.length + payload().length);
        System.arraycopy(payload(), 0, expected, prefix.length, payload().length);
        assertArrayEquals(expected, arr.EncodeToBytes());
    }

    @Test public void coseValidatesPublishedTag() throws Exception {
        assertTrue(publishedMac().Validate(emac()));
    }

    @Test public void coseCreatesPublishedTag() throws Exception {
        var mac = new MAC0Message();
        mac.addAttribute(HeaderKeys.Algorithm, CBORObject.FromObject(5), Attribute.PROTECTED);
        mac.SetContent(payload());
        mac.Create(emac());
        assertArrayEquals(EXPECTED_MAC, CBORObject.DecodeFromBytes(mac.EncodeToBytes()).get(3).GetByteString());
    }

    @Test public void alteredSyntheticPayloadFails() throws Exception {
        var mac = publishedMac();
        byte[] changed = payload();
        changed[changed.length - 1] ^= 1;
        mac.SetContent(changed);
        assertFalse(mac.Validate(emac()));
    }
}
