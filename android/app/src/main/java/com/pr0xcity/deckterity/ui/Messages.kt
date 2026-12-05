package com.pr0xcity.deckterity.ui

import androidx.annotation.StringRes
import com.pr0xcity.deckterity.R
import com.pr0xcity.deckterity.protocol.ErrorCode
import com.pr0xcity.deckterity.session.Link

@StringRes
fun linkMessage(lk: Link): Int =
    when (lk) {
        Link.Idle -> R.string.link_idle
        Link.Connecting -> R.string.link_connecting
        is Link.Online -> R.string.link_online
        is Link.Refused -> R.string.link_refused
    }

@StringRes
fun errorMessage(ec: ErrorCode): Int =
    when (ec) {
        ErrorCode.BAD_MESSAGE -> R.string.error_bad_message
        ErrorCode.UNKNOWN_ITEM -> R.string.error_unknown_item
        ErrorCode.FORBIDDEN -> R.string.error_forbidden
        ErrorCode.RATE_LIMITED -> R.string.error_rate_limited
        ErrorCode.ACTION_FAILED -> R.string.error_action_failed
    }
