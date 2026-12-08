package com.pr0xcity.deckterity.session

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.Build
import com.pr0xcity.deckterity.crypto.Pins
import java.net.Inet4Address
import java.net.InetAddress
import kotlinx.coroutines.CompletableDeferred

class NsdFinder(cx: Context, private val net: LocalNetwork) : ServiceFinder {
    private val manager = cx.getSystemService(NsdManager::class.java)

    override suspend fun find(fp: String, port: Int, ms: Long): Endpoint? {
        val d = CompletableDeferred<Endpoint>()
        val dl = Discovery(manager, Resolver(fp.encodeToByteArray(), net.lans(), d), d)
        manager.discoverServices(SERVICE_TYPE, NsdManager.PROTOCOL_DNS_SD, dl)
        try {
            return awaitWithin(d, ms)
        } finally {
            dl.stop()
        }
    }

    private class Discovery(
        private val nm: NsdManager,
        private val rs: Resolver,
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
            if (!found.isCompleted) nm.resolveService(si, rs)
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
        private val ls: List<Lan>,
        private val found: CompletableDeferred<Endpoint>,
    ) : NsdManager.ResolveListener {
        override fun onServiceResolved(si: NsdServiceInfo) {
            val tx = si.attributes[FP_KEY] ?: return
            if (!Pins.same(tx, fp)) return
            val h = Subnet.pick(addresses(si), ls) ?: return
            found.complete(Endpoint(h, si.port))
        }

        override fun onResolveFailed(si: NsdServiceInfo, ec: Int) = Unit

        @Suppress("DEPRECATION")
        private fun addresses(si: NsdServiceInfo): List<String> {
            val all: List<InetAddress> =
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) si.hostAddresses else listOfNotNull(si.host)
            val out = ArrayList<String>()
            for (a in all) {
                if (a !is Inet4Address) continue
                out.add(a.hostAddress ?: continue)
            }
            return out
        }
    }

    companion object {
        private const val SERVICE_TYPE = "_deckterity._tcp"
        private const val FP_KEY = "fp"
    }
}
