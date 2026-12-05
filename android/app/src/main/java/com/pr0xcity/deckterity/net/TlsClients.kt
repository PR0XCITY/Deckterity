package com.pr0xcity.deckterity.net

import java.util.concurrent.TimeUnit
import javax.net.ssl.KeyManager
import javax.net.ssl.SSLContext
import javax.net.ssl.X509KeyManager
import okhttp3.ConnectionSpec
import okhttp3.OkHttpClient
import okhttp3.TlsVersion

object TlsClients {
    private const val CONNECT_TIMEOUT_S = 5L
    private const val PING_INTERVAL_S = 10L

    fun pairing(pn: ByteArray): OkHttpClient = build(PinnedTrustManager(pn), arrayOf())

    fun session(pn: ByteArray, km: X509KeyManager): OkHttpClient = build(PinnedTrustManager(pn), arrayOf(km))

    private fun build(tm: PinnedTrustManager, km: Array<KeyManager>): OkHttpClient {
        val cx = SSLContext.getInstance("TLS")
        cx.init(km, arrayOf(tm), null)

        val sp = ConnectionSpec.Builder(ConnectionSpec.RESTRICTED_TLS)
            .tlsVersions(TlsVersion.TLS_1_3, TlsVersion.TLS_1_2)
            .build()

        return OkHttpClient.Builder()
            .sslSocketFactory(cx.socketFactory, tm)
            .hostnameVerifier(PinnedHostnameVerifier(tm))
            .connectionSpecs(listOf(sp))
            .connectTimeout(CONNECT_TIMEOUT_S, TimeUnit.SECONDS)
            .pingInterval(PING_INTERVAL_S, TimeUnit.SECONDS)
            .retryOnConnectionFailure(false)
            .followRedirects(false)
            .build()
    }
}
