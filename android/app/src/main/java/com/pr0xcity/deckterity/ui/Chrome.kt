package com.pr0xcity.deckterity.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.pr0xcity.deckterity.session.Link

val RAIL_WIDTH = 64.dp

@Composable
fun SideRail(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier = modifier
            .fillMaxHeight()
            .width(RAIL_WIDTH)
            .padding(vertical = 14.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(6.dp),
        content = content,
    )
}

@Composable
fun RailButton(icon: String, label: String, onClick: () -> Unit) {
    IconButton(onClick = onClick) {
        DeckIcon(icon, MaterialTheme.colorScheme.onSurfaceVariant, 24.dp, label)
    }
}

@Composable
fun StatusDot(lk: Link) {
    val cl by animateColorAsState(targetValue = linkColor(lk), label = "link")
    Box(
        modifier = Modifier
            .padding(vertical = 10.dp)
            .size(10.dp)
            .clip(CircleShape)
            .background(cl),
    )
}

@Composable
fun DeckIcon(nm: String?, tint: Color, sz: Dp, label: String? = null) {
    val iv = DeckIcons.get(nm) ?: return
    Icon(imageVector = iv, contentDescription = label, tint = tint, modifier = Modifier.size(sz))
}

@Composable
private fun linkColor(lk: Link): Color =
    when (lk) {
        is Link.Online -> Positive
        Link.Connecting -> MaterialTheme.colorScheme.primary
        Link.Idle -> Muted
        is Link.Refused -> MaterialTheme.colorScheme.error
    }
