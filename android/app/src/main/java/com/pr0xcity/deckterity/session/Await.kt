package com.pr0xcity.deckterity.session

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.withTimeoutOrNull

suspend fun <T> awaitWithin(d: Deferred<T>, ms: Long): T? = withTimeoutOrNull(ms, DeferredWaiter(d)::await)

private class DeferredWaiter<T>(private val d: Deferred<T>) {
    @Suppress("UNUSED_PARAMETER")
    suspend fun await(cs: CoroutineScope): T = d.await()
}
