package com.pr0xcity.deckterity.pair

import com.pr0xcity.deckterity.crypto.B64
import com.pr0xcity.deckterity.crypto.Pins
import java.net.URLDecoder

class PairInvite(
    val hosts: List<String>,
    val pairPort: Int,
    val mainPort: Int,
    val fp: ByteArray,
    val token: ByteArray,
    val pcName: String,
)

object InviteParser {
    private const val PREFIX = "deckterity://pair?"
    private const val MAX_LENGTH = 512
    private const val TOKEN_SIZE = 16
    private const val MAX_NAME = 63
    private const val MAX_PORT = 65_535
    private const val MAX_HOSTS = 8
    private val KEYS = setOf("v", "h", "p", "m", "fp", "t", "n")
    private val OCTET = "(25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])"
    private val IPV4 = Regex("$OCTET([.]$OCTET){3}")
    private val PORT = Regex("[1-9][0-9]{0,4}")
    private val CONTROL = Regex("[\u0000-\u001F\u007F]")

    fun parse(tx: String): PairInvite? {
        if (tx.length > MAX_LENGTH || !tx.startsWith(PREFIX)) return null
        val qs = fields(tx.substring(PREFIX.length)) ?: return null
        if (qs.keys != KEYS || qs["v"] != "1") return null

        val h = hosts(qs.getValue("h")) ?: return null
        val p = port(qs.getValue("p")) ?: return null
        val m = port(qs.getValue("m")) ?: return null

        val fp = B64.fromUrl(qs.getValue("fp"))
        if (fp == null || fp.size != Pins.SIZE) return null
        val tk = B64.fromUrl(qs.getValue("t"))
        if (tk == null || tk.size != TOKEN_SIZE) return null

        val n = name(qs.getValue("n")) ?: return null
        return PairInvite(h, p, m, fp, tk, n)
    }

    private fun fields(qs: String): Map<String, String>? {
        val out = HashMap<String, String>()
        for (pr in qs.split('&')) {
            val ix = pr.indexOf('=')
            if (ix <= 0) return null
            if (out.put(pr.substring(0, ix), pr.substring(ix + 1)) != null) return null
        }
        return out
    }

    private fun hosts(s: String): List<String>? {
        val hs = s.split(',')
        if (hs.size > MAX_HOSTS || hs.toSet().size != hs.size) return null
        for (h in hs) if (!IPV4.matches(h)) return null
        return hs
    }

    private fun port(s: String): Int? {
        if (!PORT.matches(s)) return null
        val n = s.toInt()
        return if (n <= MAX_PORT) n else null
    }

    private fun name(s: String): String? {
        val n = try {
            URLDecoder.decode(s, "UTF-8")
        } catch (e: IllegalArgumentException) {
            return null
        }
        if (n.isBlank() || n.length > MAX_NAME || CONTROL.containsMatchIn(n)) return null
        return n
    }
}
