// Word row, "⋯" action menu and the state that applies actions (same behaviour as the website).

package com.babylanguage.app.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.Status
import com.babylanguage.app.data.Word
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.rowBackground
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

@Composable
fun WordRow(word: Word, onMenu: (Word) -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(rowBackground(word.state), Shape8)
            .alpha(if (word.hidden) 0.4f else 1f)
            .padding(10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text(word.rank?.toString() ?: "", color = Palette.faint, fontSize = 11.sp, textAlign = TextAlign.End, modifier = Modifier.widthIn(min = 38.dp))
        Column {
            Text(word.text, color = Palette.text, fontSize = 16.sp, fontWeight = FontWeight.Medium)
            word.reading?.let { Text(it, color = Palette.muted, fontSize = 11.sp) }
        }
        Text(
            word.translation ?: "—",
            color = Palette.muted,
            fontSize = 15.sp,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
        word.inSource?.takeIf { it > 0 }?.let { Text("×$it", color = Palette.faint, fontSize = 11.sp) }
        Text("${word.encounters}", color = Palette.muted, fontSize = 13.sp, textAlign = TextAlign.End, modifier = Modifier.widthIn(min = 22.dp))
        Box(Modifier.clickable { onMenu(word) }.padding(4.dp)) {
            LineIcon(AppIcon.More, Palette.muted, 20.dp, "Actions")
        }
    }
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
