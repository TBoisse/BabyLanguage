// Extraction result: word list (same blocks as the vocabulary) and the coloured annotated text.

package com.babylanguage.app.ui.screens

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.os.Build
import android.widget.Toast
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.CircularProgressIndicator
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
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.Extraction
import com.babylanguage.app.data.ExtractionDetail
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.AnnotatedText
import com.babylanguage.app.ui.components.AppIcon
import com.babylanguage.app.ui.components.Arrow
import com.babylanguage.app.ui.components.Card
import com.babylanguage.app.ui.components.Chip
import com.babylanguage.app.ui.components.Empty
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Loading
import com.babylanguage.app.ui.components.Logo
import com.babylanguage.app.ui.components.StateLegend
import com.babylanguage.app.ui.components.WordMenu
import com.babylanguage.app.ui.components.rememberWordMenu
import com.babylanguage.app.ui.components.wordBlocks
import com.babylanguage.app.ui.components.wordColumns
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okio.source

@Composable
fun ExtractionScreen(session: Session, nav: NavHostController, id: Int) {
    val scope = rememberCoroutineScope()
    val focus = LocalFocusManager.current
    var data by remember { mutableStateOf<ExtractionDetail?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var view by rememberSaveable { mutableStateOf("words") }
    var title by remember { mutableStateOf<String?>(null) } // being edited; null = not loaded
    val context = LocalContext.current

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

    val detail = data
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val columns = wordColumns(maxWidth)
        val rows = remember(detail?.words, columns) { detail?.words.orEmpty().chunked(columns) }
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
            item {
                Logo()
                Row(
                    Modifier.padding(bottom = 16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Box(Modifier.offset(x = (-12).dp)) { Arrow(AppIcon.Back, "Retour aux extractions", color = Palette.accent) { nav.popBackStack() } }
                    BasicTextField(
                        value = title.orEmpty(),
                        onValueChange = { title = it.take(255) },
                        singleLine = true,
                        textStyle = TextStyle(color = Palette.text, fontSize = 14.sp),
                        cursorBrush = SolidColor(Palette.accent),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { focus.clearFocus() }),
                        modifier = Modifier.weight(1f).offset(x = (-12).dp).onFocusChanged { if (!it.isFocused) saveTitle() },
                        decorationBox = { inner ->
                            if (title.isNullOrEmpty()) {
                                Text(detail?.title.orEmpty(), color = Palette.muted, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                            inner()
                        },
                    )
                    detail?.takeIf { it.status == "done" }?.let { Text("${it.wordCount} mots", color = Palette.faint, fontSize = 14.sp) }
                }
                ErrorText(error ?: menu.error)
            }
            when {
                detail == null -> if (error == null) item { Loading(Modifier.padding(vertical = 64.dp)) }
                detail.status == "failed" -> item { Card { Text(detail.error.orEmpty(), color = Palette.red) } }
                detail.status != "done" -> item {
                    Column(
                        Modifier.fillMaxWidth().padding(vertical = 64.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        CircularProgressIndicator(color = Palette.accent)
                        Text("Extraction en cours…", color = Palette.muted, fontSize = 14.sp)
                    }
                }
                else -> {
                    val hasText = detail.segments != null
                    if (hasText) {
                        item {
                            Row(Modifier.padding(bottom = 12.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                Chip("Mots", view == "words") { view = "words" }
                                Chip("Texte", view == "text") { view = "text" }
                                Spacer(Modifier.weight(1f))
                                Text(
                                    "Copier le texte",
                                    color = Palette.muted,
                                    fontSize = 14.sp,
                                    modifier = Modifier.clickable { copyText(context, detail) }.padding(horizontal = 12.dp, vertical = 8.dp),
                                )
                            }
                        }
                    }
                    if (view == "words" || !hasText) {
                        if (rows.isNotEmpty()) item { Description(ideographic = session.languages[session.profile?.sourceLang]?.ideographic == true) }
                        wordBlocks(rows, columns) { menu.open(it) }
                        if (rows.isEmpty()) item { Empty("Aucun mot retenu dans cette source.") }
                    } else {
                        item { AnnotatedText(detail) { menu.open(it, withInfo = true) } }
                    }
                }
            }
        }
    }
    session.profile?.let { WordMenu(menu, it.id) }
}

/** What the blocks show, and their order. */
@Composable
private fun Description(ideographic: Boolean) {
    Column(Modifier.padding(bottom = 16.dp)) {
        Text(
            "Chaque bloc donne le rang du mot dans la langue, sa ${if (ideographic) "lecture, sa " else ""}traduction, " +
                "ses occurrences dans la source et vos rencontres. Les mots les plus présents dans le texte extrait viennent en premier. " +
                "La couleur indique où vous en êtes.",
            color = Palette.muted,
            fontSize = 14.sp,
            modifier = Modifier.padding(bottom = 4.dp),
        )
        StateLegend()
    }
}

private fun copyText(context: Context, detail: ExtractionDetail) {
    val text = detail.segmentPairs().joinToString("") { it.first }
    try {
        context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText(detail.title, text))
        // Android 13+ shows its own confirmation.
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) Toast.makeText(context, "Texte copié", Toast.LENGTH_SHORT).show()
    } catch (_: RuntimeException) { // text too large for the clipboard (about 1 MB)
        Toast.makeText(context, "Texte trop long pour être copié", Toast.LENGTH_SHORT).show()
    }
}
