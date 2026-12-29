// Word block, "⋯" action menu and the state that applies actions (same behaviour as the website).

package com.babylanguage.app.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.Status
import com.babylanguage.app.data.Word
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.stateColor
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

private val GAP = 8.dp
private val BLOCK_MIN_WIDTH = 156.dp

/** Blocks on one line, for the width available. */
fun wordColumns(width: Dp): Int = maxOf(1, ((width + GAP) / (BLOCK_MIN_WIDTH + GAP)).toInt())

/** Grid of words (`rows`: words cut by `wordColumns`); the blocks of a line have the same height. */
fun LazyListScope.wordBlocks(rows: List<List<Word>>, columns: Int, onMenu: (Word) -> Unit) {
    items(rows, key = { it.first().lemmaId }, contentType = { "words" }) { row ->
        Row(Modifier.padding(bottom = GAP).height(IntrinsicSize.Max), horizontalArrangement = Arrangement.spacedBy(GAP)) {
            row.forEach { WordBlock(it, Modifier.weight(1f).fillMaxHeight(), onMenu) }
            repeat(columns - row.size) { Spacer(Modifier.weight(1f)) }
        }
    }
}

/** Square-cornered block in the colour of the state of the word. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun WordBlock(word: Word, modifier: Modifier, onMenu: (Word) -> Unit) {
    val stateColor = stateColor(word.state)
    val color = if (stateColor != null) Palette.primary else Palette.text
    Column(
        modifier.alpha(if (word.hidden) 0.4f else 1f).background(stateColor ?: Palette.line).padding(8.dp),
        verticalArrangement = Arrangement.SpaceBetween,
    ) {
        Box(Modifier.fillMaxWidth().heightIn(min = 40.dp)) {
            Text(
                word.rank?.toString() ?: "",
                color = color,
                fontSize = 40.sp,
                lineHeight = 40.sp,
                letterSpacing = (-2).sp,
                fontWeight = FontWeight.ExtraBold,
                maxLines = 1,
                softWrap = false,
            )
            Box(Modifier.align(Alignment.TopEnd).clip(RoundedCornerShape(6.dp)).clickable { onMenu(word) }.padding(4.dp)) {
                LineIcon(AppIcon.More, color, 20.dp, "Actions")
            }
        }
        Column(Modifier.padding(vertical = 4.dp)) {
            Text(word.text, color = color, fontSize = 20.sp, lineHeight = 25.sp, fontWeight = FontWeight.ExtraBold)
            word.reading?.let { Text(it, color = color, fontSize = 12.sp) }
            Text(word.translation ?: "—", color = color, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            word.inSource?.takeIf { it > 0 }?.let { Count("Dans la source", it, color) }
            Count("Rencontres", word.encounters, color)
        }
    }
}

@Composable
private fun Count(label: String, value: Int, color: Color) {
    Text(
        buildAnnotatedString {
            append("$label : ")
            withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append("$value") }
        },
        color = color,
        fontSize = 12.sp,
    )
}

private val ACTIONS = listOf(
    Triple(Status.UNKNOWN, "Inconnu", Color.Transparent),
    Triple(Status.TO_LEARN, "À apprendre", Palette.orange),
    Triple(Status.KNOWN, "Appris", Palette.accent),
)

/** Open word of the "⋯" menu + optimistic update. `onChange` receives the word with its new state. */
class WordMenuState(private val scope: CoroutineScope, private val onChange: (Word) -> Unit) {
    var word by mutableStateOf<Word?>(null)
        private set
    var showInfo by mutableStateOf(false)
        private set
    var error by mutableStateOf<String?>(null)
        private set

    fun open(target: Word, withInfo: Boolean = false) {
        error = null
        showInfo = withInfo
        word = target
    }

    fun close() {
        word = null
    }

    fun apply(profileId: Int, action: String) {
        val previous = word ?: return
        word = null
        onChange(
            previous.copy(
                status = if (action in listOf(Status.UNKNOWN, Status.TO_LEARN, Status.KNOWN)) action else previous.status,
                hidden = when (action) {
                    "hide" -> true
                    "show" -> false
                    else -> previous.hidden
                },
            ),
        )
        scope.launch {
            try {
                val updated = Api.send<Word>(
                    "/profiles/$profileId/words/${previous.lemmaId}",
                    "PATCH",
                    buildJsonObject { put("action", action) },
                )
                onChange(updated.copy(inSource = previous.inSource))
            } catch (e: Exception) {
                onChange(previous)
                error = e.userMessage
            }
        }
    }
}

@Composable
fun rememberWordMenu(onChange: (Word) -> Unit): WordMenuState {
    val scope = rememberCoroutineScope()
    val latest by rememberUpdatedState(onChange)
    return remember { WordMenuState(scope) { latest(it) } }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WordMenu(state: WordMenuState, profileId: Int) {
    val word = state.word ?: return
    ModalBottomSheet(
        onDismissRequest = state::close,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = Palette.surface,
    ) {
        Column(Modifier.padding(bottom = 16.dp)) {
            if (state.showInfo) {
                Column(Modifier.padding(horizontal = 20.dp, vertical = 12.dp)) {
                    Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(word.text, color = Palette.text, fontSize = 16.sp, fontWeight = FontWeight.Medium)
                        word.reading?.let { Text(it, color = Palette.muted, fontSize = 11.sp) }
                    }
                    Text(word.translation ?: "—", color = Palette.muted, modifier = Modifier.padding(top = 2.dp))
                }
                HorizontalDivider(color = Palette.line)
            }
            ACTIONS.forEach { (action, label, dot) ->
                MenuItem(onClick = { state.apply(profileId, action) }) {
                    Box(
                        Modifier
                            .size(10.dp)
                            .background(dot, CircleShape)
                            .then(if (action == Status.UNKNOWN) Modifier.border(1.dp, Palette.faint, CircleShape) else Modifier),
                    )
                    Text(label, color = if (word.status == action) Palette.accent else Palette.text, fontSize = 16.sp)
                }
            }
            HorizontalDivider(color = Palette.line)
            MenuItem(onClick = { state.apply(profileId, if (word.hidden) "show" else "hide") }) {
                Text(if (word.hidden) "Afficher" else "Masquer", color = Palette.muted, fontSize = 16.sp)
            }
        }
    }
}

@Composable
private fun MenuItem(onClick: () -> Unit, content: @Composable () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 20.dp, vertical = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) { content() }
}
