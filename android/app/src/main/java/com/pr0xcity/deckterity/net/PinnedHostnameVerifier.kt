package com.pr0xcity.deckterity.net

import javax.net.ssl.HostnameVerifier
import javax.net.ssl.SSLPeerUnverifiedException
import javax.net.ssl.SSLSession

class PinnedHostnameVerifier(private val tm: PinnedTrustManager) : HostnameVerifier {
    override fun verify(hn: String?, ss: SSLSession?): Boolean {
        val cs = try {
            ss?.peerCertificates
        } catch (e: SSLPeerUnverifiedException) {
            null
        }
        val lf = cs?.firstOrNull() ?: return false
        return tm.matches(lf)
    }
}
