// Colours of the word blocks, above the vocabulary and the result of an extraction.

package com.babylanguage.app.ui.components

import android.os.SystemClock
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntRect
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupPositionProvider
import com.babylanguage.app.ui.Palette

/** Name, colour and meaning of the states, in the order of the learning. */
private val LEGEND = listOf(
    Triple("Inconnu", Palette.line, "Vous ne l’avez pas encore rencontré dans vos textes."),
    Triple("Vu", Palette.strongRed, "Vous l’avez rencontré dans au moins un texte, sans choisir de l’apprendre."),
    Triple("À apprendre", Palette.orange, "Vous l’avez choisi : il sera proposé comme nouveau mot dans Apprendre."),
    Triple("En cours", Palette.yellow, "Vous l’avez déjà étudié : il revient régulièrement en révision."),
    Triple("Appris", Palette.accent, "Vous l’avez marqué comme appris : il n’est plus proposé."),
)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun StateLegend() {
    FlowRow(Modifier.offset(x = (-4).dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        LEGEND.forEach { (name, color, meaning) -> LegendItem(name, color, meaning) }
    }
}

/** Colour and name of a state; a tap shows what it means, the next one or a tap elsewhere hides it. */
@Composable
private fun LegendItem(name: String, color: Color, meaning: String) {
    var open by remember { mutableStateOf(false) }
    var closedAt by remember { mutableLongStateOf(0L) }
    Box {
        Row(
            Modifier
                .clip(RoundedCornerShape(6.dp))
                // The tap that hides the bubble also arrives here: it must not show it again.
                .clickable(onClickLabel = "Afficher la signification") { open = SystemClock.uptimeMillis() - closedAt > 500 }
                .padding(horizontal = 4.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Box(Modifier.size(12.dp).background(color))
            Text(name, color = Palette.text, fontSize = 14.sp)
        }
        if (open) {
            val margin = with(LocalDensity.current) { 16.dp.roundToPx() }
            Popup(
                remember(margin) { UnderAnchor(margin) },
                onDismissRequest = {
                    open = false
                    closedAt = SystemClock.uptimeMillis()
                },
            ) {
                Column(
                    Modifier
                        .width(256.dp)
                        .background(Palette.surface, Shape8)
                        .border(1.dp, Palette.line, Shape8)
                        .padding(horizontal = 12.dp, vertical = 8.dp),
                ) {
                    Text(name, color = Palette.text, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                    Text(meaning, color = Palette.muted, fontSize = 14.sp)
                }
            }
        }
    }
}

/** Under what was tapped, kept inside the window. */
private class UnderAnchor(private val margin: Int) : PopupPositionProvider {
    override fun calculatePosition(anchorBounds: IntRect, windowSize: IntSize, layoutDirection: LayoutDirection, popupContentSize: IntSize) =
        IntOffset(anchorBounds.left.coerceIn(margin, maxOf(margin, windowSize.width - popupContentSize.width - margin)), anchorBounds.bottom)
}
