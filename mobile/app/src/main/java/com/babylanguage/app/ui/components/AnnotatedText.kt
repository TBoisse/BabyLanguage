// Text of an extraction with its words coloured by state; a tap on a word opens its menu.

package com.babylanguage.app.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withLink
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.data.ExtractionDetail
import com.babylanguage.app.data.Status
import com.babylanguage.app.data.Word
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.textBackground

/** Switches, coloured like the words: they are also the legend. */
private val STATES = listOf(
    Triple(Status.SEEN, "Vus", Palette.strongRed),
    Triple(Status.TO_LEARN, "À apprendre", Palette.orange),
    Triple(Status.LEARNING, "En cours", Palette.yellow),
    Triple(Status.KNOWN, "Appris", Palette.accent),
)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AnnotatedText(detail: ExtractionDetail, onWord: (Word) -> Unit) {
    var off by remember { mutableStateOf(emptySet<String>()) } // all on when the screen opens
    val byId = remember(detail.words) { detail.words.associateBy { it.lemmaId } }
    val segments = remember(detail.segments) { detail.segmentPairs() }
    val text = buildAnnotatedString {
        segments.forEachIndexed { i, (part, lemmaId) ->
            val word = lemmaId?.let(byId::get)
            if (word == null) {
                append(part)
            } else {
                // A hidden word is not coloured in the text.
                val style = SpanStyle(background = if (word.state in off) Color.Transparent else textBackground(word.state))
                withLink(LinkAnnotation.Clickable("w$i", TextLinkStyles(style)) { onWord(word) }) { append(part) }
            }
        }
    }
    Column {
        FlowRow(Modifier.padding(bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            Toggle("Tous", off.isEmpty(), color = Palette.muted) { on ->
                off = if (on) emptySet() else STATES.map { it.first }.toSet()
            }
            STATES.forEach { (state, label, color) ->
                Toggle(label, state !in off, color = color) { on -> off = if (on) off - state else off + state }
            }
        }
        Text(text, color = Palette.text, fontSize = 18.sp, lineHeight = 34.sp)
    }
}
