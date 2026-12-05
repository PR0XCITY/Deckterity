package com.pr0xcity.deckterity.ui

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

val Accent = Color(0xFF7C9CFF)
val Positive = Color(0xFF5BD69A)
val Muted = Color(0xFF8A90A0)

private val DeckColors = darkColorScheme(
    primary = Accent,
    onPrimary = Color(0xFF0B0D12),
    primaryContainer = Color(0xFF263052),
    onPrimaryContainer = Color(0xFFDCE3FF),
    secondary = Positive,
    onSecondary = Color(0xFF0B0D12),
    background = Color(0xFF0B0D11),
    onBackground = Color(0xFFE8EAF0),
    surface = Color(0xFF0B0D11),
    onSurface = Color(0xFFE8EAF0),
    surfaceVariant = Color(0xFF1A1D25),
    onSurfaceVariant = Color(0xFFC4C8D4),
    surfaceContainer = Color(0xFF14161C),
    surfaceContainerHigh = Color(0xFF1A1D25),
    surfaceContainerHighest = Color(0xFF232733),
    outline = Color(0xFF3A3F4C),
    outlineVariant = Color(0xFF262A34),
    error = Color(0xFFFF6B6B),
    onError = Color(0xFF0B0D12),
)

private val DeckShapes = Shapes(
    small = RoundedCornerShape(10.dp),
    medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(22.dp),
)

@Composable
fun DeckTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = DeckColors, shapes = DeckShapes, content = content)
}
