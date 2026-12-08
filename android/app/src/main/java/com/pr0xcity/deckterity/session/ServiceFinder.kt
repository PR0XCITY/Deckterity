package com.pr0xcity.deckterity.session

data class Endpoint(val host: String, val port: Int)

interface ServiceFinder {
    suspend fun find(fp: String, port: Int, ms: Long): Endpoint?
}

class FirstFinder(private val fs: List<ServiceFinder>) : ServiceFinder {
    override suspend fun find(fp: String, port: Int, ms: Long): Endpoint? {
        for (f in fs) {
            val ep = f.find(fp, port, ms)
            if (ep != null) return ep
        }
        return null
    }
}
