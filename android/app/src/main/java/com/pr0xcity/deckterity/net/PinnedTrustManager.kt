package com.pr0xcity.deckterity.net

import com.pr0xcity.deckterity.crypto.Pins
import java.security.cert.Certificate
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.Date
import javax.net.ssl.X509TrustManager

class PinnedTrustManager(pn: ByteArray, private val now: () -> Date = ::Date) : X509TrustManager {
    private val pin = pn.copyOf()

    @Volatile
    var verifiedSpki: ByteArray? = null
        private set

    init {
        if (pin.size != Pins.SIZE) throw IllegalArgumentException("pin must be a SHA-256 digest")
    }

    fun matches(c: Certificate): Boolean = Pins.same(Pins.sha256(c.publicKey.encoded), pin)

    override fun checkServerTrusted(ch: Array<out X509Certificate>?, at: String?) {
        val lf = ch?.firstOrNull() ?: throw CertificateException("empty server chain")
        if (!matches(lf)) throw CertificateException("server key does not match the pin")
        lf.checkValidity(now())
        verifiedSpki = lf.publicKey.encoded
    }

    override fun checkClientTrusted(ch: Array<out X509Certificate>?, at: String?) {
        throw CertificateException("client certificates are not trusted here")
    }

    override fun getAcceptedIssuers(): Array<X509Certificate> = arrayOf()
}
