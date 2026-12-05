package com.pr0xcity.deckterity.session

import com.pr0xcity.deckterity.net.TlsClients
import com.pr0xcity.deckterity.protocol.Ack
import com.pr0xcity.deckterity.protocol.ClientMessage
import com.pr0xcity.deckterity.protocol.Codec
import com.pr0xcity.deckterity.protocol.ErrorReply
import com.pr0xcity.deckterity.protocol.Hello
import com.pr0xcity.deckterity.protocol.Layout
import com.pr0xcity.deckterity.protocol.Ping
import com.pr0xcity.deckterity.protocol.Pong
import com.pr0xcity.deckterity.protocol.StateUpdate
import com.pr0xcity.deckterity.protocol.Welcome
import com.pr0xcity.deckterity.store.PairedPc
import com.pr0xcity.deckterity.store.PairingStore
import javax.net.ssl.X509KeyManager
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import okhttp3.HttpUrl
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener

class SessionClient(
    pc: PairedPc,
    km: X509KeyManager,
    private val finder: ServiceFinder,
    private val store: PairingStore,
) {
    private val http = TlsClients.session(pc.pin, km)
    private val backoff = Backoff()
    private val linkState = MutableStateFlow<Link>(Link.Idle)
    private val layoutState = MutableStateFlow<Layout?>(null)
    private var paired = pc
    private var job: Job? = null

    @Volatile
    private var socket: WebSocket? = null

    val deviceId: String = pc.deviceId
    val link: StateFlow<Link> = linkState.asStateFlow()
    val layout: StateFlow<Layout?> = layoutState.asStateFlow()

    fun start(sc: CoroutineScope) {
        if (job == null) job = sc.launch(block = ::runLoop)
    }

    fun stop() {
        job?.cancel()
        job = null
        socket?.close(NORMAL_CLOSURE, null)
        socket = null
        linkState.value = Link.Idle
    }

    fun send(m: ClientMessage): Boolean = socket?.send(Codec.encode(m)) ?: false

    private suspend fun runLoop(cs: CoroutineScope) {
        var nsd = false
        while (cs.isActive) {
            if (nsd) relocate()
            val ls = SessionListener()
            val cd = connect(ls)
            if (cd in REFUSALS) {
                linkState.value = Link.Refused(cd)
                return
            }

            linkState.value = Link.Connecting
            nsd = !ls.welcomed && !nsd
            delay(backoff.next())
        }
    }

    private suspend fun connect(ls: SessionListener): Int {
        linkState.value = Link.Connecting
        val ul = HttpUrl.Builder().scheme("https").host(paired.host).port(paired.port).addPathSegment("v1").build()
        val ws = http.newWebSocket(Request.Builder().url(ul).build(), ls)
        socket = ws
        try {
            while (true) {
                val cd = awaitWithin(ls.closed, PING_EVERY_MS)
                if (cd != null) return cd
                if (ls.welcomed) ws.send(Codec.encode(Ping(nowMs())))
            }
        } finally {
            ws.cancel()
            socket = null
        }
    }

    private suspend fun relocate() {
        val ep = finder.find(paired.shortFp, DISCOVERY_MS) ?: return
        if (ep.host == paired.host && ep.port == paired.port) return
        paired = paired.copy(host = ep.host, port = ep.port)
        store.save(paired)
    }

    private fun nowMs(): Long = System.nanoTime() / NANOS_PER_MS

    private inner class SessionListener : WebSocketListener() {
        val closed = CompletableDeferred<Int>()

        @Volatile
        var welcomed = false

        override fun onOpen(ws: WebSocket, rs: Response) {
            ws.send(Codec.encode(Hello(PROTOCOL_VERSION, APP_NAME)))
        }

        override fun onMessage(ws: WebSocket, tx: String) {
            val m = Codec.decode(tx)
            if (!welcomed) {
                if (m is Welcome) welcome(m) else ws.cancel()
                return
            }
            when (m) {
                is Layout -> layoutState.value = m
                is Pong -> pong(m)
                is StateUpdate, is Ack, is ErrorReply -> Unit
                else -> ws.cancel()
            }
        }

        override fun onClosing(ws: WebSocket, cd: Int, rn: String) {
            ws.close(NORMAL_CLOSURE, null)
            closed.complete(cd)
        }

        override fun onClosed(ws: WebSocket, cd: Int, rn: String) {
            closed.complete(cd)
        }

        override fun onFailure(ws: WebSocket, t: Throwable, rs: Response?) {
            closed.complete(FAILED)
        }

        private fun welcome(m: Welcome) {
            welcomed = true
            backoff.reset()
            layoutState.value = m.layout
            linkState.value = Link.Online(m.caps.remoteInput, null)
        }

        private fun pong(m: Pong) {
            val cu = linkState.value as? Link.Online ?: return
            linkState.value = cu.copy(rttMs = nowMs() - m.t)
        }
    }

    companion object {
        private const val PROTOCOL_VERSION = 1
        private const val APP_NAME = "deckterity-android"
        private const val NORMAL_CLOSURE = 1000
        private const val FAILED = -1
        private const val PING_EVERY_MS = 5_000L
        private const val DISCOVERY_MS = 5_000L
        private const val NANOS_PER_MS = 1_000_000L
        private val REFUSALS = setOf(1008, 4000)
    }
}
