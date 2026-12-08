package com.pr0xcity.deckterity.session

data class Lan(val ip: Int, val prefix: Int, val gateway: Int?)

object Subnet {
    const val MIN_PREFIX = 22
    private const val BITS = 32
    private const val OCTET = 0xFF
    private const val OCTETS = 4

    fun mask(pf: Int): Int = if (pf <= 0) 0 else -1 shl (BITS - pf)

    fun same(a: Int, b: Int, pf: Int): Boolean = (a and mask(pf)) == (b and mask(pf))

    fun text(ip: Int): String {
        val sb = StringBuilder()
        for (i in OCTETS - 1 downTo 0) {
            if (sb.isNotEmpty()) sb.append('.')
            sb.append((ip ushr (i * Byte.SIZE_BITS)) and OCTET)
        }
        return sb.toString()
    }

    fun parse(tx: String): Int? {
        val ps = tx.split('.')
        if (ps.size != OCTETS) return null
        var v = 0
        for (p in ps) {
            val n = p.toIntOrNull() ?: return null
            if (n !in 0..OCTET) return null
            v = (v shl Byte.SIZE_BITS) or n
        }
        return v
    }

    fun fromBytes(b: ByteArray): Int? {
        if (b.size != OCTETS) return null
        var v = 0
        for (x in b) v = (v shl Byte.SIZE_BITS) or (x.toInt() and OCTET)
        return v
    }

    fun hosts(ln: Lan): List<Int> {
        val pf = maxOf(ln.prefix, MIN_PREFIX)
        val nw = ln.ip and mask(pf)
        val n = 1 shl (BITS - pf)
        val out = ArrayList<Int>(n)
        for (i in 1 until n - 1) {
            val h = nw + i
            if (h != ln.ip) out.add(h)
        }
        return out
    }

    fun pick(cs: List<String>, ln: Lan?): String? {
        if (ln != null) {
            for (c in cs) {
                val v = parse(c) ?: continue
                if (same(v, ln.ip, ln.prefix)) return c
            }
        }
        return cs.firstOrNull()
    }
}
