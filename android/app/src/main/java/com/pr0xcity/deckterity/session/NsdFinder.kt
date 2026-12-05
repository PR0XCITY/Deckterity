package com.pr0xcity.deckterity.session

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import com.pr0xcity.deckterity.crypto.Pins
import java.net.Inet4Address
import kotlinx.coroutines.CompletableDeferred

class NsdFinder(cx: Context) : ServiceFinder {
    private val manager = cx.getSystemService(NsdManager::class.java)

    override suspend fun find(fp: String, ms: Long): Endpoint? {
        val d = CompletableDeferred<Endpoint>()
        val dl = Discovery(manager, fp.encodeToByteArray(), d)
        manager.discoverServices(SERVICE_TYPE, NsdManager.PROTOCOL_DNS_SD, dl)
        try {
            return awaitWithin(d, ms)
        } finally {
            dl.stop()
        }
    }

    private class Discovery(
        private val nm: NsdManager,
        private val fp: ByteArray,
        private val found: CompletableDeferred<Endpoint>,
    ) : NsdManager.DiscoveryListener {
        @Volatile
        private var running = false

        fun stop() {
            if (!running) return
            running = false
            try {
                nm.stopServiceDiscovery(this)
            } catch (e: IllegalArgumentException) {
                return
            }
        }

        override fun onDiscoveryStarted(st: String) {
            running = true
        }

        @Suppress("DEPRECATION")
        override fun onServiceFound(si: NsdServiceInfo) {
            if (!found.isCompleted) nm.resolveService(si, Resolver(fp, found))
        }

        override fun onServiceLost(si: NsdServiceInfo) = Unit

        override fun onDiscoveryStopped(st: String) {
            running = false
        }

        override fun onStartDiscoveryFailed(st: String, ec: Int) {
            running = false
        }

        override fun onStopDiscoveryFailed(st: String, ec: Int) {
            running = false
        }
    }

    private class Resolver(
        private val fp: ByteArray,
        private val found: CompletableDeferred<Endpoint>,
    ) : NsdManager.ResolveListener {
        @Suppress("DEPRECATION")
        override fun onServiceResolved(si: NsdServiceInfo) {
            val tx = si.attributes[FP_KEY] ?: return
            if (!Pins.same(tx, fp)) return
            val h = si.host as? Inet4Address ?: return
            val ad = h.hostAddress ?: return
            found.complete(Endpoint(ad, si.port))
        }

        override fun onResolveFailed(si: NsdServiceInfo, ec: Int) = Unit
    }

    companion object {
        private const val SERVICE_TYPE = "_deckterity._tcp"
        private const val FP_KEY = "fp"
    }
}
