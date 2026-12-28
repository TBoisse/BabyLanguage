// Same palette as the website.

package com.babylanguage.app.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

object Palette {
    val primary = Color(0xFF0A0A0A)
    val accent = Color(0xFF22C55E)
    val surface = Color(0xFF141414)
    val line = Color(0xFF262626)
    val text = Color(0xFFF5F5F5)
    val muted = Color(0xFFA3A3A3)
    val faint = Color(0xFF737373)
    val red = Color(0xFFF87171)
    val strongRed = Color(0xFFEF4444)
    val orange = Color(0xFFF97316)
    val yellow = Color(0xFFFACC15)
}

/** Background of a word row, depending on its state (`Word.state`). */
fun rowBackground(state: String): Color = when (state) {
    "seen" -> Color(239, 68, 68).copy(alpha = 0.2f)
    "to_learn" -> Color(249, 115, 22).copy(alpha = 0.2f)
    "learning" -> Color(250, 204, 21).copy(alpha = 0.2f)
    "known" -> Color(34, 197, 94).copy(alpha = 0.2f)
    "hidden" -> Color(115, 115, 115).copy(alpha = 0.1f)
    else -> Color.Transparent
}

/** Annotated text: single words in running text need stronger colours than the rows. */
fun textBackground(state: String): Color = when (state) {
    "seen" -> Color(239, 68, 68).copy(alpha = 0.45f)
    "to_learn" -> Color(249, 115, 22).copy(alpha = 0.45f)
    "learning" -> Color(250, 204, 21).copy(alpha = 0.4f)
    "known" -> Color(34, 197, 94).copy(alpha = 0.4f)
    else -> Color.Transparent
}

@Composable
fun BabyLanguageTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = darkColorScheme(
            primary = Palette.accent,
            onPrimary = Palette.primary,
            background = Palette.primary,
            onBackground = Palette.text,
            surface = Palette.surface,
            onSurface = Palette.text,
            surfaceContainerLow = Palette.surface,
            onSurfaceVariant = Palette.muted,
            outline = Palette.line,
            error = Palette.red,
        ),
        content = content,
    )
}
