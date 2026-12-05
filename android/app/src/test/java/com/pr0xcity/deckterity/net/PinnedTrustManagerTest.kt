package com.pr0xcity.deckterity.net

import com.pr0xcity.deckterity.crypto.Pins
import java.math.BigInteger
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.cert.CertificateException
import java.security.cert.CertificateExpiredException
import java.security.cert.CertificateNotYetValidException
import java.security.cert.X509Certificate
import java.security.spec.ECGenParameterSpec
import java.util.Date
import org.bouncycastle.asn1.x500.X500Name
import org.bouncycastle.cert.jcajce.JcaX509CertificateConverter
import org.bouncycastle.cert.jcajce.JcaX509v3CertificateBuilder
import org.bouncycastle.operator.jcajce.JcaContentSignerBuilder
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class PinnedTrustManagerTest {
    private val server = keyPair()
    private val other = keyPair()
    private val day = 86_400_000L
    private val now = Date(1_800_000_000_000L)
    private val pin = Pins.sha256(server.public.encoded)
    private val tm = PinnedTrustManager(pin, ::fixedNow)

    @Test
    fun acceptsPinnedCurrentLeaf() {
        assertNull(tm.verifiedSpki)
        tm.checkServerTrusted(arrayOf(cert(server, -day, day)), "ECDHE_ECDSA")
        assertTrue(tm.matches(cert(server, -day, day)))
        assertArrayEquals(server.public.encoded, tm.verifiedSpki)
    }

    @Test
    fun rejectsOtherKeyEvenWithSameSubject() {
        val ch = arrayOf(cert(other, -day, day))
        assertThrows(CertificateException::class.java, ThrowingCheck(tm, ch)::run)
        assertFalse(tm.matches(ch[0]))
        assertNull(tm.verifiedSpki)
    }

    @Test
    fun onlyTheLeafCounts() {
        val ch = arrayOf(cert(other, -day, day), cert(server, -day, day))
        assertThrows(CertificateException::class.java, ThrowingCheck(tm, ch)::run)
    }

    @Test
    fun rejectsExpiredLeaf() {
        val ch = arrayOf(cert(server, -2 * day, -day))
        assertThrows(CertificateExpiredException::class.java, ThrowingCheck(tm, ch)::run)
    }

    @Test
    fun rejectsLeafNotYetValid() {
        val ch = arrayOf(cert(server, day, 2 * day))
        assertThrows(CertificateNotYetValidException::class.java, ThrowingCheck(tm, ch)::run)
    }

    @Test
    fun rejectsEmptyAndMissingChains() {
        assertThrows(CertificateException::class.java, ThrowingCheck(tm, arrayOf())::run)
        assertThrows(CertificateException::class.java, ThrowingCheck(tm, null)::run)
    }

    @Test
    fun neverTrustsClients() {
        val ch = arrayOf(cert(server, -day, day))
        assertThrows(CertificateException::class.java, ClientCheck(tm, ch)::run)
        assertEquals(0, tm.acceptedIssuers.size)
    }

    @Test
    fun pinMustBeSha256Sized() {
        assertThrows(IllegalArgumentException::class.java, BadPin(ByteArray(31))::run)
        assertThrows(IllegalArgumentException::class.java, BadPin(ByteArray(0))::run)
    }

    @Test
    fun pinIsCopiedOnConstruction() {
        val pn = pin.copyOf()
        val pt = PinnedTrustManager(pn, ::fixedNow)
        pn.fill(0)
        assertTrue(pt.matches(cert(server, -day, day)))
    }

    private fun fixedNow(): Date = now

    private fun keyPair(): KeyPair {
        val kg = KeyPairGenerator.getInstance("EC")
        kg.initialize(ECGenParameterSpec("secp256r1"))
        return kg.generateKeyPair()
    }

    private fun cert(kp: KeyPair, fm: Long, to: Long): X509Certificate {
        val nm = X500Name("CN=deckterity.local")
        val bd = JcaX509v3CertificateBuilder(nm, BigInteger.ONE, Date(now.time + fm), Date(now.time + to), nm, kp.public)
        val sg = JcaContentSignerBuilder("SHA256withECDSA").build(kp.private)
        return JcaX509CertificateConverter().getCertificate(bd.build(sg))
    }

    private class ThrowingCheck(private val tm: PinnedTrustManager, private val ch: Array<X509Certificate>?) {
        fun run() = tm.checkServerTrusted(ch, "ECDHE_ECDSA")
    }

    private class ClientCheck(private val tm: PinnedTrustManager, private val ch: Array<X509Certificate>) {
        fun run() = tm.checkClientTrusted(ch, "ECDHE_ECDSA")
    }

    private class BadPin(private val pn: ByteArray) {
        fun run() {
            PinnedTrustManager(pn)
        }
    }
}
