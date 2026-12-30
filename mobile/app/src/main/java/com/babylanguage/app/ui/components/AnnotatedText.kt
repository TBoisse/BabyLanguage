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
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLayoutResult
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
private val TEXT_SIZE = 18.sp

/** Word of the text: its characters, and whether it touches another word (Japanese). */
private class Mark(val lemmaId: Int, val start: Int, val end: Int, val joined: Boolean)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AnnotatedText(detail: ExtractionDetail, onWord: (Word) -> Unit) {
    var off by remember { mutableStateOf(emptySet<String>()) } // all on when the screen opens
    val byId = remember(detail.words) { detail.words.associateBy { it.lemmaId } }
    val currentById by rememberUpdatedState(byId)
    val currentOnWord by rememberUpdatedState(onWord)
    // The text does not depend on the states: changing one only redraws the blocks behind it.
    val lemmas = remember(byId.keys) { byId.keys }
    val (text, marks) = remember(detail.segments, lemmas) {
        val marks = mutableListOf<Mark>()
        val text = buildAnnotatedString {
            detail.segmentPairs().forEach { (part, lemmaId) ->
                if (lemmaId == null || lemmaId !in lemmas) {
                    append(part)
                    return@forEach
                }
                val start = length
                withLink(
                    LinkAnnotation.Clickable("w$start", TextLinkStyles(SpanStyle())) { currentById[lemmaId]?.let(currentOnWord) },
                ) { append(part) }
                marks += Mark(lemmaId, start, length, joined = marks.lastOrNull()?.end == start)
            }
        }
        text to marks
    }
    var layout by remember { mutableStateOf<TextLayoutResult?>(null) }
    val density = LocalDensity.current
    val blocks = remember(layout, marks) {
        // A layout of the previous text may still be there for one frame. Only the characters are compared:
        // Compose adds the styles of the links to the text it lays out.
        layout?.takeIf { it.layoutInput.text.text == text.text }?.let { with(density) { blocks(it, marks, TEXT_SIZE.toPx(), 2.dp.toPx()) } }.orEmpty()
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
        Text(
            text,
            color = Palette.text,
            fontSize = TEXT_SIZE,
            lineHeight = 36.sp,
            onTextLayout = { layout = it },
            modifier = Modifier.drawBehind {
                blocks.forEach { (lemmaId, rect) ->
                    // A hidden word is not coloured in the text.
                    val state = byId[lemmaId]?.state?.takeIf { it !in off } ?: return@forEach
                    textBackground(state)?.let { drawRoundRect(it, rect.topLeft, rect.size, CornerRadius(4.dp.toPx())) }
                }
            },
        )
    }
}

/** Blocks behind the words, one per line they are on, as high as the characters: a
 *  background set on the text itself would fill the whole height of the line. */
private fun blocks(layout: TextLayoutResult, marks: List<Mark>, size: Float, margin: Float): List<Pair<Int, Rect>> = buildList {
    marks.forEachIndexed { i, mark ->
        val joinedAfter = marks.getOrNull(i + 1)?.joined == true
        for (line in layout.getLineForOffset(mark.start)..layout.getLineForOffset(mark.end - 1)) {
            val first = maxOf(mark.start, layout.getLineStart(line))
            val last = minOf(mark.end, layout.getLineEnd(line, visibleEnd = true)) - 1
            if (last < first) continue
            val baseline = layout.getLineBaseline(line)
            add(
                mark.lemmaId to Rect(
                    layout.getBoundingBox(first).left - if (mark.joined) 0f else margin,
                    baseline - 0.95f * size,
                    layout.getBoundingBox(last).right + if (joinedAfter) 0f else margin,
                    baseline + 0.27f * size,
                ),
            )
        }
    }
}
