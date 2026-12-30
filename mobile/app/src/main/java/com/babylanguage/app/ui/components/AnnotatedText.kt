// Text of an extraction with its words coloured by state; a tap on a word opens its menu.

package com.babylanguage.app.ui.components

import android.content.Context
import android.graphics.Paint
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
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withLink
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import androidx.core.content.edit
import com.babylanguage.app.data.ExtractionDetail
import com.babylanguage.app.data.Status
import com.babylanguage.app.data.Word
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.textBackground
import java.util.Locale

/** Switches, coloured like the words: they are also the legend. */
private val STATES = listOf(
    Triple(Status.SEEN, "Vus", Palette.strongRed),
    Triple(Status.TO_LEARN, "À apprendre", Palette.orange),
    Triple(Status.LEARNING, "En cours", Palette.yellow),
    Triple(Status.KNOWN, "Appris", Palette.accent),
)
private val TEXT_SIZE = 18.sp
private const val READING_SIZE = 0.6f // of the size of the text

/** Kanji of the text and their reading. */
private class Ruby(val start: Int, val end: Int, val reading: String)

/** Part of a reading, above the characters of a line. */
private class RubyLine(val text: String, val center: Float, val baseline: Float)

/** Word of the text: its characters, and whether it touches another word (Japanese). */
private class Mark(val lemmaId: Int, val start: Int, val end: Int, val joined: Boolean)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AnnotatedText(detail: ExtractionDetail, onWord: (Word) -> Unit) {
    var off by remember { mutableStateOf(emptySet<String>()) } // all on when the screen opens
    val byId = remember(detail.words) { detail.words.associateBy { it.lemmaId } }
    val currentById by rememberUpdatedState(byId)
    val currentOnWord by rememberUpdatedState(onWord)
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("babylanguage", Context.MODE_PRIVATE) }
    var readings by remember { mutableStateOf(prefs.getBoolean(READINGS_KEY, false)) }
    val available = remember(detail.rubies) { rubies(detail) }
    val shown = if (readings) available else emptyList()
    // The text does not depend on the states: changing one only redraws the blocks behind it.
    val lemmas = remember(byId.keys) { byId.keys }
    val (text, marks) = remember(detail.segments, lemmas, shown) {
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
            // Room for the readings wider than their kanji.
            shown.filter { it.end <= length }.forEach {
                val kanji = it.end - it.start
                val missing = it.reading.length * READING_SIZE - kanji
                if (missing > 0) addStyle(SpanStyle(letterSpacing = (missing / kanji).em), it.start, it.end)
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

    val rubyLines = remember(layout, shown) {
        layout?.takeIf { it.layoutInput.text.text == text.text }?.let { rubyLines(it, shown, with(density) { TEXT_SIZE.toPx() }) }.orEmpty()
    }
    val paint = remember(density) {
        Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Palette.muted.toArgb()
            textSize = with(density) { TEXT_SIZE.toPx() } * READING_SIZE
            textAlign = Paint.Align.CENTER
            textLocale = Locale.JAPANESE
        }
    }

    Column {
        if (available.isNotEmpty()) {
            Toggle("Lecture en hiragana", readings) {
                readings = it
                prefs.edit { putBoolean(READINGS_KEY, it) }
            }
        }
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
            lineHeight = if (shown.isEmpty()) 36.sp else 49.5.sp,
            onTextLayout = { layout = it },
            // The first line needs room above it too.
            modifier = Modifier.padding(top = if (shown.isEmpty()) 0.dp else 16.dp).drawBehind {
                blocks.forEach { (lemmaId, rect) ->
                    // A hidden word is not coloured in the text.
                    val state = byId[lemmaId]?.state?.takeIf { it !in off } ?: return@forEach
                    textBackground(state)?.let { drawRoundRect(it, rect.topLeft, rect.size, CornerRadius(4.dp.toPx())) }
                }
                drawIntoCanvas { canvas -> rubyLines.forEach { canvas.nativeCanvas.drawText(it.text, it.center, it.baseline, paint) } }
            },
        )
    }
}

private const val READINGS_KEY = "readings"

private fun rubies(detail: ExtractionDetail): List<Ruby> = buildList {
    var start = 0
    detail.readings().forEach { (length, reading) ->
        if (reading != null && length > 0) add(Ruby(start, start + length, reading))
        start += length
    }
}

/** Where to draw the readings, centered above their kanji; one cut by the end of a line is shared
 *  between the two lines, in proportion to the kanji. */
private fun rubyLines(layout: TextLayoutResult, rubies: List<Ruby>, size: Float): List<RubyLine> = buildList {
    rubies.filter { it.end <= layout.layoutInput.text.length }.forEach { ruby ->
        val kanji = ruby.end - ruby.start
        for (line in layout.getLineForOffset(ruby.start)..layout.getLineForOffset(ruby.end - 1)) {
            val first = maxOf(ruby.start, layout.getLineStart(line))
            val last = minOf(ruby.end, layout.getLineEnd(line, visibleEnd = true)) - 1
            if (last < first) continue
            val part = ruby.reading.substring(
                (first - ruby.start) * ruby.reading.length / kanji,
                (last + 1 - ruby.start) * ruby.reading.length / kanji,
            )
            val center = (layout.getBoundingBox(first).left + layout.getBoundingBox(last).right) / 2
            add(RubyLine(part, center, layout.getLineBaseline(line) - 1.08f * size))
        }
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
