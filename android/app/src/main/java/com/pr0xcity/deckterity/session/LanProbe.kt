package com.pr0xcity.deckterity.session

import java.io.IOException
import java.net.InetSocketAddress
import java.net.Socket
import javax.net.SocketFactory
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope

class LanProbe(private val net: LocalNetwork, private val clock: () -> Long = System::currentTimeMillis) : ServiceFinder {
    private var lastScan = Long.MIN_VALUE / 2

    override suspend fun find(fp: String, port: Int, ms: Long): Endpoint? {
        val ln = net.lan() ?: return null
        val sf = net.socketFactory()
        val gw = ln.gateway
        if (gw != null && gw != ln.ip && open(Subnet.text(gw), port, sf)) return Endpoint(Subnet.text(gw), port)

        val nw = clock()
        if (nw - lastScan < SCAN_EVERY_MS) return null
        lastScan = nw
        for (bt in Subnet.hosts(ln).chunked(BATCH)) {
            val hs = coroutineScope(BatchProbe(bt, port, sf)::run)
            if (hs != null) return Endpoint(hs, port)
        }
        return null
    }

    private suspend fun open(h: String, pt: Int, sf: SocketFactory): Boolean =
        coroutineScope(HostProbe(h, pt, sf)::launch)

    private class BatchProbe(private val bt: List<Int>, private val pt: Int, private val sf: SocketFactory) {
        suspend fun run(cs: CoroutineScope): String? {
            val ds = ArrayList<Deferred<Boolean>>(bt.size)
            for (h in bt) ds.add(cs.async(Dispatchers.IO, block = HostProbe(Subnet.text(h), pt, sf)::run))
            val rs = ds.awaitAll()
            for (i in rs.indices) if (rs[i]) return Subnet.text(bt[i])
            return null
        }
    }

    private class HostProbe(private val h: String, private val pt: Int, private val sf: SocketFactory) {
        suspend fun launch(cs: CoroutineScope): Boolean = cs.async(Dispatchers.IO, block = ::run).await()

        @Suppress("UNUSED_PARAMETER")
        fun run(cs: CoroutineScope): Boolean =
            try {
                sf.createSocket().use(::connect)
                true
            } catch (e: IOException) {
                false
            }

        private fun connect(sk: Socket) {
            sk.connect(InetSocketAddress(h, pt), CONNECT_MS)
        }
    }

    companion object {
        private const val CONNECT_MS = 400
        private const val BATCH = 64
        private const val SCAN_EVERY_MS = 60_000L
    }
}
