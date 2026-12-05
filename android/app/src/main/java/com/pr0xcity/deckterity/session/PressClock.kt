package com.pr0xcity.deckterity.session

class PressClock(private val capacity: Int = DEFAULT_CAPACITY) {
    private val sentAt = LinkedHashMap<Long, Long>()

    @Synchronized
    fun mark(sq: Long, now: Long) {
        if (sentAt.size == capacity) sentAt.remove(sentAt.keys.first())
        sentAt[sq] = now
    }

    @Synchronized
    fun take(sq: Long): Long? = sentAt.remove(sq)

    companion object {
        const val DEFAULT_CAPACITY = 256
    }
}
