// Extraction result: word list (same rows as the vocabulary) and the coloured annotated text.

package com.babylanguage.app.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.withLink
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.ExtractionDetail
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Word
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.Card
import com.babylanguage.app.ui.components.Chip
import com.babylanguage.app.ui.components.Empty
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Loading
import com.babylanguage.app.ui.components.WordMenu
import com.babylanguage.app.ui.components.WordRow
import com.babylanguage.app.ui.components.rememberWordMenu
import com.babylanguage.app.ui.textBackground
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

@Composable
fun ExtractionScreen(session: Session, nav: NavHostController, id: Int) {
    val scope = rememberCoroutineScope()
    val focus = LocalFocusManager.current
    var data by remember { mutableStateOf<ExtractionDetail?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var view by rememberSaveable { mutableStateOf("words") }
    var title by remember { mutableStateOf<String?>(null) } // being edited; null = not loaded
    var textColors by remember { mutableStateOf(true) } // always on when the screen opens

    // Load, then poll while a video is still being processed in the background.
    LaunchedEffect(id) {
        while (true) {
            try {
                val detail = Api.get<ExtractionDetail>("/extractions/$id")
                data = detail
                if (title == null) title = detail.customTitle.orEmpty()
                if (!detail.inProgress) break
            } catch (e: Exception) {
                error = e.userMessage
                break
            }
            delay(3000)
        }
    }

    val menu = rememberWordMenu { updated ->
        data = data?.let { current ->
            current.copy(words = current.words.map { if (it.lemmaId == updated.lemmaId) updated.copy(inSource = it.inSource) else it })
        }
    }

    // Title editable at any time; emptied = default title (first words of the text).
    fun saveTitle() {
        val current = data ?: return
        val edited = title?.trim() ?: return
        if (edited == current.customTitle.orEmpty()) return
        scope.launch {
            try {
                val body = buildJsonObject { put("title", if (edited.isEmpty()) JsonNull else JsonPrimitive(edited)) }
                val updated = Api.send<ExtractionDetail>("/extractions/$id", "PATCH", body)
                data = data?.copy(title = updated.title, customTitle = updated.customTitle)
                title = updated.customTitle.orEmpty()
            } catch (e: Exception) {
                error = e.userMessage
            }
        }
    }

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("←", color = Palette.muted, fontSize = 20.sp, modifier = Modifier.clickable { nav.popBackStack() }.padding(4.dp))
            BasicTextField(
                value = title.orEmpty(),
                onValueChange = { title = it.take(255) },
                singleLine = true,
                textStyle = TextStyle(color = Palette.text, fontSize = 13.sp),
                cursorBrush = SolidColor(Palette.accent),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                keyboardActions = KeyboardActions(onDone = { focus.clearFocus() }),
                modifier = Modifier.weight(1f).onFocusChanged { if (!it.isFocused) saveTitle() },
                decorationBox = { inner ->
                    if (title.isNullOrEmpty()) Text(data?.title.orEmpty(), color = Palette.muted, fontSize = 13.sp, maxLines = 1)
                    inner()
                },
            )
            data?.takeIf { it.status == "done" }?.let { Text("${it.wordCount} mots", color = Palette.muted) }
        }
        ErrorText(error ?: menu.error)

        val detail = data
        when {
            detail == null -> if (error == null) Loading()
            detail.status == "failed" -> Card { Text(detail.error.orEmpty(), color = Palette.red) }
            detail.status != "done" -> Column(
                Modifier.fillMaxSize(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically),
            ) {
                CircularProgressIndicator(color = Palette.accent)
                Text("Extraction en cours…", color = Palette.muted)
            }
            else -> {
                val hasText = detail.segments != null
                if (hasText) {
                    Row(Modifier.padding(bottom = 12.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Chip("Mots", view == "words") { view = "words" }
                        Chip("Texte", view == "text") { view = "text" }
                    }
                }
                if (view == "words" || !hasText) {
                    LazyColumn(verticalArrangement = Arrangement.spacedBy(4.dp), contentPadding = PaddingValues(bottom = 16.dp)) {
                        items(detail.words, key = { it.lemmaId }) { word -> WordRow(word) { menu.open(it) } }
                        if (detail.words.isEmpty()) item { Empty("Aucun mot retenu dans cette source.") }
                    }
                } else {
                    AnnotatedText(detail, textColors, { textColors = it }) { menu.open(it, withInfo = true) }
                }
            }
        }
    }
    session.profile?.let { WordMenu(menu, it.id) }
}

@Composable
private fun AnnotatedText(detail: ExtractionDetail, colors: Boolean, onColors: (Boolean) -> Unit, onWord: (Word) -> Unit) {
    val byId = remember(detail.words) { detail.words.associateBy { it.lemmaId } }
    val segments = remember(detail.segments) { detail.segmentPairs() }
    val text = buildAnnotatedString {
        segments.forEachIndexed { i, (part, lemmaId) ->
            val word = lemmaId?.let(byId::get)
            if (word == null) {
                append(part)
            } else {
                // A hidden word is not coloured in the text.
                val style = SpanStyle(background = if (colors) textBackground(word.state) else Color.Transparent)
                withLink(LinkAnnotation.Clickable("w$i", TextLinkStyles(style)) { onWord(word) }) { append(part) }
            }
        }
    }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
        Row(Modifier.fillMaxWidth().padding(bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End), verticalAlignment = Alignment.CenterVertically) {
            Text("Couleurs", color = Palette.muted)
            Switch(
                checked = colors,
                onCheckedChange = onColors,
                colors = SwitchDefaults.colors(
                    checkedTrackColor = Palette.accent,
                    checkedThumbColor = Palette.text,
                    uncheckedTrackColor = Palette.line,
                    uncheckedThumbColor = Palette.text,
                    uncheckedBorderColor = Palette.line,
                ),
            )
        }
        Text(text, color = Palette.text, fontSize = 18.sp, lineHeight = 34.sp)
    }
}
