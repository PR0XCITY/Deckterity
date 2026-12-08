package com.pr0xcity.deckterity.session

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import java.net.Inet4Address
import java.net.NetworkInterface
import java.net.SocketException
import javax.net.SocketFactory

class LocalNetwork(cx: Context) {
    private val manager = cx.getSystemService(ConnectivityManager::class.java)

    fun lans(): List<Lan> {
        val out = ArrayList<Lan>()
        val wn = wifi()
        val wl = wn?.let(manager::getLinkProperties)?.let(::wifiLan)
        if (wl != null) out.add(wl)
        val skip = externalInterfaces()
        for (ln in interfaceLans(skip)) {
            if (Subnet.inAny(ln.ip, out) == null) out.add(ln)
        }
        return out
    }

    fun socketFactoryFor(host: String): SocketFactory {
        val ip = Subnet.parse(host) ?: return SocketFactory.getDefault()
        val wn = wifi() ?: return SocketFactory.getDefault()
        val wl = manager.getLinkProperties(wn)?.let(::wifiLan) ?: return SocketFactory.getDefault()
        return if (Subnet.same(ip, wl.ip, wl.prefix)) wn.socketFactory else SocketFactory.getDefault()
    }

    @Suppress("DEPRECATION")
    private fun wifi(): Network? {
        for (nw in manager.allNetworks) {
            val nc = manager.getNetworkCapabilities(nw) ?: continue
            if (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) return nw
        }
        return null
    }

    @Suppress("DEPRECATION")
    private fun externalInterfaces(): Set<String> {
        val out = HashSet<String>()
        for (nw in manager.allNetworks) {
            val nc = manager.getNetworkCapabilities(nw) ?: continue
            if (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) continue
            val nm = manager.getLinkProperties(nw)?.interfaceName ?: continue
            out.add(nm)
        }
        return out
    }

    private fun wifiLan(lp: LinkProperties): Lan? {
        var ip: Int? = null
        var pf = 0
        for (la in lp.linkAddresses) {
            val a = la.address as? Inet4Address ?: continue
            ip = Subnet.fromBytes(a.address)
            pf = la.prefixLength
            break
        }
        val v = ip ?: return null
        var gw: Int? = null
        for (rt in lp.routes) {
            val g = rt.gateway as? Inet4Address ?: continue
            if (rt.isDefaultRoute) {
                gw = Subnet.fromBytes(g.address)
                break
            }
        }
        return Lan(v, pf, gw, wifi = true)
    }

    private fun interfaceLans(skip: Set<String>): List<Lan> {
        val out = ArrayList<Lan>()
        val ns = try {
            NetworkInterface.getNetworkInterfaces()
        } catch (e: SocketException) {
            null
        } ?: return out
        for (ni in ns) {
            if (!usable(ni, skip)) continue
            for (ia in ni.interfaceAddresses) {
                val a = ia.address as? Inet4Address ?: continue
                val v = Subnet.fromBytes(a.address) ?: continue
                if (Subnet.isPrivate(v)) out.add(Lan(v, ia.networkPrefixLength.toInt(), null))
            }
        }
        return out
    }

    private fun usable(ni: NetworkInterface, skip: Set<String>): Boolean =
        try {
            ni.isUp && !ni.isLoopback && !ni.isVirtual && !ni.isPointToPoint && ni.name !in skip && !external(ni.name)
        } catch (e: SocketException) {
            false
        }

    private fun external(nm: String): Boolean {
        for (p in EXTERNAL_PREFIXES) if (nm.startsWith(p)) return true
        return false
    }

    companion object {
        private val EXTERNAL_PREFIXES = listOf("rmnet", "ccmni", "v4-", "tun", "ppp", "dummy", "ipsec", "clat")
    }
}
