package local.idc.lab;

import COSE.Attribute;
import COSE.HeaderKeys;
import COSE.MAC0Message;
import com.upokecenter.cbor.CBORObject;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import org.bouncycastle.asn1.x9.ECNamedCurveTable;
import org.bouncycastle.crypto.agreement.ECDHBasicAgreement;
import org.bouncycastle.crypto.digests.SHA256Digest;
import org.bouncycastle.crypto.generators.HKDFBytesGenerator;
import org.bouncycastle.crypto.params.*;
import org.bouncycastle.util.BigIntegers;
import org.junit.Test;
import static org.junit.Assert.*;

/** Fixed synthetic QR vector. Scalars 1, 2, 3 are public test keys only. */
public class QrSessionReferenceTest {
    static byte[] hex(String value) { return HexFormat.of().parseHex(value); }
    static final byte[] ENGAGEMENT = hex(
        "a30063312e30018201d818584ba4010220012158206b17d1f2e12c4247f8bce6e563a440f277037d" +
        "812deb33a0f4a13945d898c2962258204fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ece" +
        "cbb6406837bf51f50281830201a300f401f50b50000102030405060708090a0b0c0d0e0f");
    static final byte[] READER = hex(
        "a4010220012158207cf27b188d034f7e8a52380304b51ac3c08969e277f21b35a60b48fc47669978" +
        "22582007775510db8ed040293d9ac69f7430dbba7dade63ce982299e04b79d227873d1");
    static final byte[] TRANSCRIPT = hex(
        "d81858c983d8185874a30063312e30018201d818584ba4010220012158206b17d1f2e12c4247f8bc" +
        "e6e563a440f277037d812deb33a0f4a13945d898c2962258204fe342e2fe1a7f9b8ee7eb4a7c0f9e" +
        "162bce33576b315ececbb6406837bf51f50281830201a300f401f50b50000102030405060708090a" +
        "0b0c0d0e0fd818584ba4010220012158207cf27b188d034f7e8a52380304b51ac3c08969e277f21b" +
        "35a60b48fc4766997822582007775510db8ed040293d9ac69f7430dbba7dade63ce982299e04b79d" +
        "227873d1f6");
    static final byte[] PAYLOAD = hex(
        "d81858f9847444657669636541757468656e7469636174696f6e83d8185874a30063312e30018201" +
        "d818584ba4010220012158206b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945" +
        "d898c2962258204fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f502" +
        "81830201a300f401f50b50000102030405060708090a0b0c0d0e0fd818584ba4010220012158207c" +
        "f27b188d034f7e8a52380304b51ac3c08969e277f21b35a60b48fc4766997822582007775510db8e" +
        "d040293d9ac69f7430dbba7dade63ce982299e04b79d227873d1f6756f72672e69736f2e31383031" +
        "332e352e312e6d444cd81841a0");
    static final byte[] EMAC = hex(
        "eb867219d8a1346588b39dcf2c0a06d2a99d49aef54ac447827b5cc7c27a6c11");
    static final byte[] MAC = hex(
        "9e43cf8ed1df3161688a4b290db74c42061bd9733f27c03a40efcd465a8e3bc2");
    static final byte[] SK_READER = hex(
        "41a4409bd853e7bf4abb5444502ca096382a619592794bb11bcb4e8deecee161");
    static final byte[] SK_DEVICE = hex(
        "64820216d7e8cc8c26950a15dd35a6be74ff709863988d4437b554dd0005b72a");

    static CBORObject tagged(byte[] value) {
        // All fixed fixture byte strings are below 256 bytes.
        byte[] raw = new byte[value.length + 3];
        raw[0] = (byte) 0xd8;
        raw[1] = 0x18;
        raw[2] = (byte) (0x40 + value.length);
        if (value.length >= 24) {
            raw = new byte[value.length + 4];
            raw[0] = (byte) 0xd8;
            raw[1] = 0x18;
            raw[2] = 0x58;
            raw[3] = (byte) value.length;
        }
        System.arraycopy(value, 0, raw, raw.length - value.length, value.length);
        return CBORObject.DecodeFromBytes(raw);
    }

    static CBORObject transcript() {
        var arr = CBORObject.NewArray();
        arr.Add(tagged(ENGAGEMENT));
        arr.Add(tagged(READER));
        arr.Add(CBORObject.Null);
        return arr;
    }

    static byte[] derive(String label, int peer, byte[] transcriptBytes) throws Exception {
        var p = ECNamedCurveTable.getByName("secp256r1");
        var domain = new ECDomainParameters(p.getCurve(), p.getG(), p.getN(), p.getH());
        var agreement = new ECDHBasicAgreement();
        agreement.init(new ECPrivateKeyParameters(BigInteger.TWO, domain));
        var pub = new ECPublicKeyParameters(p.getG().multiply(BigInteger.valueOf(peer)), domain);
        byte[] shared = BigIntegers.asUnsignedByteArray(32, agreement.calculateAgreement(pub));
        var hkdf = new HKDFBytesGenerator(new SHA256Digest());
        hkdf.init(new HKDFParameters(shared, MessageDigest.getInstance("SHA-256").digest(transcriptBytes),
            label.getBytes(StandardCharsets.US_ASCII)));
        byte[] key = new byte[32];
        hkdf.generateBytes(key, 0, 32);
        return key;
    }

    @Test public void qrTranscriptMatchesFixedVector() {
        assertArrayEquals(TRANSCRIPT, tagged(transcript().EncodeToBytes()).EncodeToBytes());
    }

    @Test public void qrSessionAndDeviceAuthenticationKeysSeparated() throws Exception {
        assertArrayEquals(SK_READER, derive("SKReader", 1, TRANSCRIPT));
        assertArrayEquals(SK_DEVICE, derive("SKDevice", 1, TRANSCRIPT));
        assertArrayEquals(EMAC, derive("EMacKey", 3, TRANSCRIPT));
        assertFalse(java.util.Arrays.equals(EMAC, derive("EMacKey", 1, TRANSCRIPT)));
    }

    @Test public void qrPayloadAndCoseMacMatch() throws Exception {
        var auth = CBORObject.NewArray();
        auth.Add(CBORObject.FromObject("DeviceAuthentication"));
        auth.Add(transcript());
        auth.Add(CBORObject.FromObject("org.iso.18013.5.1.mDL"));
        auth.Add(tagged(hex("a0")));
        byte[] payload = tagged(auth.EncodeToBytes()).EncodeToBytes();
        assertArrayEquals(PAYLOAD, payload);
        var mac = new MAC0Message();
        mac.addAttribute(HeaderKeys.Algorithm, CBORObject.FromObject(5), Attribute.PROTECTED);
        mac.SetContent(payload);
        mac.Create(derive("EMacKey", 3, TRANSCRIPT));
        assertArrayEquals(MAC, CBORObject.DecodeFromBytes(mac.EncodeToBytes()).get(3).GetByteString());
        assertFalse(mac.Validate(derive("EMacKey", 1, TRANSCRIPT)));
        byte[] changed = TRANSCRIPT.clone();
        changed[changed.length - 1] ^= 1;
        assertFalse(mac.Validate(derive("EMacKey", 3, changed)));
    }
}
