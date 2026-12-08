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

class LanProbe(
    private val net: LocalNetwork,
    private val scan: Boolean,
    private val clock: () -> Long = System::currentTimeMillis,
) : ServiceFinder {
    private var lastScan = Long.MIN_VALUE / 2

    override suspend fun find(fp: String, port: Int, ms: Long): Endpoint? {
        if (answers(Subnet.LOOPBACK, port)) return Endpoint(Subnet.LOOPBACK, port)
        val ls = net.lans()
        for (ln in ls) {
            val gw = ln.gateway ?: continue
            if (gw != ln.ip && answers(Subnet.text(gw), port)) return Endpoint(Subnet.text(gw), port)
        }

        val nw = clock()
        if (!scan || nw - lastScan < SCAN_EVERY_MS) return null
        lastScan = nw
        for (ln in ls) {
            for (bt in Subnet.hosts(ln).chunked(BATCH)) {
                val hs = coroutineScope(BatchProbe(bt, port, net)::run)
                if (hs != null) return Endpoint(hs, port)
            }
        }
        return null
    }

    suspend fun answers(h: String, pt: Int): Boolean = coroutineScope(HostProbe(h, pt, net.socketFactoryFor(h))::launch)

    private class BatchProbe(private val bt: List<Int>, private val pt: Int, private val net: LocalNetwork) {
        suspend fun run(cs: CoroutineScope): String? {
            val ds = ArrayList<Deferred<Boolean>>(bt.size)
            for (h in bt) {
                val tx = Subnet.text(h)
                ds.add(cs.async(Dispatchers.IO, block = HostProbe(tx, pt, net.socketFactoryFor(tx))::run))
            }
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
