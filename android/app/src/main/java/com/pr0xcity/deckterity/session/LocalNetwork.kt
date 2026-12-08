package com.pr0xcity.deckterity.session

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import java.net.Inet4Address
import javax.net.SocketFactory

class LocalNetwork(cx: Context) {
    private val manager = cx.getSystemService(ConnectivityManager::class.java)

    fun lan(): Lan? {
        val lp = wifi()?.let(manager::getLinkProperties) ?: return null
        return lanOf(lp)
    }

    fun socketFactory(): SocketFactory = wifi()?.socketFactory ?: SocketFactory.getDefault()

    @Suppress("DEPRECATION")
    private fun wifi(): Network? {
        for (nw in manager.allNetworks) {
            val nc = manager.getNetworkCapabilities(nw) ?: continue
            if (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) return nw
        }
        return null
    }

    private fun lanOf(lp: LinkProperties): Lan? {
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
        return Lan(v, pf, gw)
    }
}
