// Same palette as the website.

package com.babylanguage.app.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp

object Palette {
    val primary = Color(0xFF0A0A0A)
    val accent = Color(0xFF22C55E)
    val surface = Color(0xFF141414)
    val line = Color(0xFF262626)
    val text = Color(0xFFF5F5F5)
    val muted = Color(0xFFA1A1A1)
    val faint = Color(0xFF737373)
    val off = Color(0xFF404040) // switch turned off
    val slot = Color(0xFF525252) // place to fill
    val red = Color(0xFFFF6467)
    val strongRed = Color(0xFFFB2C36)
    val softOrange = Color(0xFFFF8904)
    val orange = Color(0xFFFF6900)
    val softYellow = Color(0xFFFFDF20)
    val yellow = Color(0xFFFDC700)
    val softSky = Color(0xFF74D4FF)
    val sky = Color(0xFF00BCFF)
}

/** Colour of a word state (`Word.state`); null = no colour (unknown, hidden). */
fun stateColor(state: String): Color? = when (state) {
    "seen" -> Palette.strongRed
    "to_learn" -> Palette.orange
    "learning" -> Palette.yellow
    "known" -> Palette.accent
    else -> null
}

/** Annotated text: same colours, lighter than the blocks (words in running text). */
fun textBackground(state: String): Color? =
    stateColor(state)?.copy(alpha = if (state == "seen" || state == "to_learn") 0.45f else 0.4f)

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
        // Line height relative to the size, no letter spacing: like the website.
        typography = Typography(bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 1.45.em)),
        content = content,
    )
}
