package com.pr0xcity.deckterity.ui

import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull

object StateText {
    private const val EMPTY = "–"
    private const val SEPARATOR = " – "

    fun isOn(el: JsonElement?): Boolean = literal(el)?.booleanOrNull == true

    fun percent(el: JsonElement?): Int? = literal(el)?.intOrNull

    private fun literal(el: JsonElement?): JsonPrimitive? {
        val pr = el as? JsonPrimitive ?: return null
        return if (pr.isString) null else pr
    }

    fun format(el: JsonElement?, on: String, off: String): String =
        when (el) {
            is JsonPrimitive -> primitive(el, on, off)
            is JsonObject -> joined(el)
            else -> EMPTY
        }

    private fun primitive(el: JsonPrimitive, on: String, off: String): String {
        if (el.isString) return el.content.ifBlankDash()
        val bl = el.booleanOrNull
        if (bl != null) return if (bl) on else off
        val n = el.intOrNull ?: return EMPTY
        return "$n%"
    }

    private fun joined(ob: JsonObject): String {
        val ps = ArrayList<String>()
        for (v in ob.values) {
            val pr = v as? JsonPrimitive ?: continue
            if (pr.isString && pr.content.isNotBlank()) ps.add(pr.content)
        }
        return if (ps.isEmpty()) EMPTY else ps.joinToString(SEPARATOR)
    }

    private fun String.ifBlankDash(): String = if (isBlank()) EMPTY else this
}
