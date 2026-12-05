package com.pr0xcity.deckterity.session

data class Endpoint(val host: String, val port: Int)

interface ServiceFinder {
    suspend fun find(fp: String, ms: Long): Endpoint?
}
