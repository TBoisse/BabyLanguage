// Same line icons as the website (lucide-style paths, see templates/macros.html).

package com.babylanguage.app.ui.components

import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

enum class AppIcon(val strokes: List<String>, val dots: List<String> = emptyList(), val thick: Boolean = false) {
    Planning(listOf("M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z", "M16 2v4M8 2v4M3 10h18")),
    Extract(
        listOf(
            "M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2M7 8h8M7 12h10M7 16h6",
        ),
    ),
    Vocabulary(listOf("M2 4h6a4 4 0 0 1 4 4v13a3 3 0 0 0-3-3H2zM22 4h-6a4 4 0 0 0-4 4v13a3 3 0 0 1 3-3h7z")),
    Learn(listOf("m12 2 10 5-10 5L2 7z", "m2 17 10 5 10-5", "m2 12 10 5 10-5")),
    Profile(listOf(circle(12f, 8f, 4f), "M4 21a8 8 0 0 1 16 0")),
    More(emptyList(), listOf(circle(5f, 12f, 1.2f), circle(12f, 12f, 1.2f), circle(19f, 12f, 1.2f))),
    Back(listOf("M19 12H5M12 19l-7-7 7-7")),
    Forward(listOf("M5 12h14M12 5l7 7-7 7")),
    Check(listOf("m5 12 5 5 9-10")),
    Top(listOf("M12 22V4M4 12l8-8 8 8"), thick = true),
    Down(listOf("m6 9 6 6 6-6")),
    Play(emptyList(), listOf("M7 4v16l13-8z")),
    Search(listOf(circle(11f, 11f, 7f), "m21 21-4.3-4.3")),
    ;

    /** Built once; tinted by `Icon`. */
    val vector: ImageVector by lazy {
        val builder = ImageVector.Builder(name, 24.dp, 24.dp, 24f, 24f)
        strokes.forEach {
            builder.addPath(
                addPathNodes(it),
                stroke = SolidColor(Color.Black),
                strokeLineWidth = if (thick) 4f else 1.8f,
                strokeLineCap = if (thick) StrokeCap.Butt else StrokeCap.Round,
                strokeLineJoin = if (thick) StrokeJoin.Miter else StrokeJoin.Round,
            )
        }
        dots.forEach { builder.addPath(addPathNodes(it), fill = SolidColor(Color.Black)) }
        builder.build()
    }
}

private fun circle(cx: Float, cy: Float, r: Float) =
    "M${cx - r} ${cy}a$r $r 0 1 0 ${2 * r} 0a$r $r 0 1 0 ${-2 * r} 0z"

@Composable
fun LineIcon(icon: AppIcon, color: Color, size: Dp = 24.dp, contentDescription: String? = null) {
    Icon(icon.vector, contentDescription, Modifier.size(size), tint = color)
}
