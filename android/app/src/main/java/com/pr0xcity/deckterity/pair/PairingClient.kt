package com.pr0xcity.deckterity.pair

import com.pr0xcity.deckterity.crypto.B64
import com.pr0xcity.deckterity.crypto.ClientKeyStore
import com.pr0xcity.deckterity.crypto.PairProof
import com.pr0xcity.deckterity.crypto.Pins
import com.pr0xcity.deckterity.crypto.Sas
import com.pr0xcity.deckterity.net.PinnedTrustManager
import com.pr0xcity.deckterity.net.TlsClients
import com.pr0xcity.deckterity.protocol.Codec
import com.pr0xcity.deckterity.protocol.PairDenied
import com.pr0xcity.deckterity.protocol.PairOk
import com.pr0xcity.deckterity.protocol.PairPending
import com.pr0xcity.deckterity.protocol.PairRequest
import com.pr0xcity.deckterity.store.PairedPc
import java.io.ByteArrayInputStream
import java.security.GeneralSecurityException
import java.security.ProviderException
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.util.UUID
import javax.net.SocketFactory
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import okhttp3.HttpUrl
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener

class PairingClient(private val keys: ClientKeyStore, private val deviceName: String) {
    private val current = MutableStateFlow<PairState>(PairState.Idle)
    private var listener: PairListener? = null

    val state: StateFlow<PairState> = current.asStateFlow()

    @Synchronized
    fun connecting() {
        listener?.abandon()
        listener = null
        current.value = PairState.Connecting
    }

    @Synchronized
    fun start(iv: PairInvite, host: String, sf: SocketFactory) {
        listener?.abandon()
        current.value = PairState.Connecting

        val ul = HttpUrl.Builder().scheme("https").host(host).port(iv.pairPort).addPathSegment("pair").build()
        val tm = PinnedTrustManager(iv.fp)
        val ls = PairListener(iv, host, tm)
        listener = ls
        TlsClients.pairing(tm).newBuilder().socketFactory(sf).build().newWebSocket(Request.Builder().url(ul).build(), ls)
    }

    @Synchronized
    fun cancel() {
        listener?.abandon()
        listener = null
        current.value = PairState.Idle
    }

    fun reject(f: PairFailure) {
        current.value = PairState.Failed(f)
    }

    private inner class PairListener(
        private val iv: PairInvite,
        private val host: String,
        private val tm: PinnedTrustManager,
    ) : WebSocketListener() {
        private var socket: WebSocket? = null
        private var clientSpki: ByteArray? = null
        private var expected: String? = null
        private var keyCreated = false
        private var finished = false

        @Synchronized
        fun abandon() {
            finished = true
            socket?.cancel()
        }

        @Synchronized
        override fun onOpen(ws: WebSocket, rs: Response) {
            socket = ws
            if (finished) return ws.cancel()

            val sv = tm.verifiedSpki
            if (sv == null || !Pins.same(Pins.sha256(sv), iv.fp)) return fail(PairFailure.MISMATCH)

            try {
                sendRequest(ws, sv)
            } catch (e: GeneralSecurityException) {
                fail(PairFailure.UNREACHABLE)
            } catch (e: ProviderException) {
                fail(PairFailure.UNREACHABLE)
            }
        }

        @Synchronized
        override fun onMessage(ws: WebSocket, tx: String) {
            if (finished) return
            when (val m = Codec.decode(tx)) {
                is PairPending -> confirm(m)
                is PairOk -> complete(ws, m)
                PairDenied -> fail(PairFailure.DENIED)
                else -> fail(PairFailure.MISMATCH)
            }
        }

        @Synchronized
        override fun onClosing(ws: WebSocket, cd: Int, rn: String) {
            ws.close(NORMAL_CLOSURE, null)
            closedEarly()
        }

        @Synchronized
        override fun onClosed(ws: WebSocket, cd: Int, rn: String) {
            closedEarly()
        }

        @Synchronized
        override fun onFailure(ws: WebSocket, t: Throwable, rs: Response?) {
            closedEarly()
        }

        private fun sendRequest(ws: WebSocket, sv: ByteArray) {
            keyCreated = true
            val cl = keys.create().encoded
            val sg = keys.sign(PairProof.payload(iv.token, iv.fp))
            clientSpki = cl
            expected = Sas.compute(sv, cl, iv.token)

            val rq = PairRequest(PROTOCOL_VERSION, B64.url(iv.token), deviceName, B64.std(cl), B64.std(sg))
            ws.send(Codec.encode(rq))
        }

        private fun confirm(m: PairPending) {
            val ex = expected
            if (ex == null || current.value != PairState.Connecting) return fail(PairFailure.MISMATCH)
            if (!Pins.same(m.sas.encodeToByteArray(), ex.encodeToByteArray())) return fail(PairFailure.MISMATCH)
            current.value = PairState.Confirm(ex)
        }

        private fun complete(ws: WebSocket, m: PairOk) {
            val cl = clientSpki
            val der = B64.fromStd(m.cert)
            if (cl == null || der == null || current.value !is PairState.Confirm) return fail(PairFailure.MISMATCH)
            if (!certMatches(der, cl) || !isUuid(m.deviceId)) return fail(PairFailure.MISMATCH)

            finished = true
            val pc = PairedPc(host, iv.mainPort, B64.url(iv.fp), iv.pcName, m.deviceId, B64.std(der))
            current.value = PairState.Paired(pc)
            ws.close(NORMAL_CLOSURE, null)
        }

        private fun closedEarly() {
            if (finished) return
            fail(if (current.value is PairState.Confirm) PairFailure.DENIED else PairFailure.UNREACHABLE)
        }

        private fun fail(f: PairFailure) {
            finished = true
            socket?.cancel()
            if (keyCreated) keys.delete()
            current.value = PairState.Failed(f)
        }
    }

    private fun certMatches(der: ByteArray, cl: ByteArray): Boolean =
        try {
            val ct = CertificateFactory.getInstance("X.509").generateCertificate(ByteArrayInputStream(der))
            ct is X509Certificate && Pins.same(ct.publicKey.encoded, cl) && validNow(ct)
        } catch (e: GeneralSecurityException) {
            false
        }

    private fun validNow(ct: X509Certificate): Boolean =
        try {
            ct.checkValidity()
            true
        } catch (e: GeneralSecurityException) {
            false
        }

    private fun isUuid(s: String): Boolean =
        try {
            UUID.fromString(s).toString() == s.lowercase()
        } catch (e: IllegalArgumentException) {
            false
        }

    companion object {
        private const val PROTOCOL_VERSION = 1
        private const val NORMAL_CLOSURE = 1000
    }
}
