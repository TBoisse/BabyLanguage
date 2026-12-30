// Search, sources and pages of the library, shared with the choice of the texts of a program.

package com.babylanguage.app.ui.components

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.data.Images
import com.babylanguage.app.ui.Palette
import java.net.URLEncoder
import okio.source

val SOURCE_LABELS = mapOf("text" to "Texte", "youtube" to "YouTube", "video" to "Vidéo", "images" to "Images")

/** The search waits for a pause in the typing. */
const val SEARCH_DELAY = 350L

/** Parameters of a page of the library. */
fun libraryParams(query: String, source: String, page: Int): String =
    "page=$page&q=${URLEncoder.encode(query.trim(), "UTF-8")}" + if (source.isEmpty()) "" else "&source=$source"

/** `source` empty = all of them. */
@Composable
fun LibraryFilters(query: String, source: String, onDone: () -> Unit, onChange: (query: String, source: String) -> Unit) {
    Column(Modifier.padding(bottom = 8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Input(
            query,
            { onChange(it.take(255), source) },
            "Titre ou passage",
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            leadingIcon = AppIcon.Search,
            onDone = onDone,
        )
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            (listOf("" to "Tous") + SOURCE_LABELS.toList()).forEach { (value, label) ->
                Chip(label, source == value) { onChange(query, value) }
            }
        }
    }
}

/** Nothing when there is a single page. */
@Composable
fun Pager(page: Int, pages: Int, onPage: (Int) -> Unit) {
    if (pages <= 1) return
    Row(Modifier.offset(x = (-12).dp), verticalAlignment = Alignment.CenterVertically) {
        Arrow(AppIcon.Back, "Page précédente", page > 1) { onPage(page - 1) }
        Text("$page / $pages", color = Palette.muted, fontSize = 14.sp)
        Arrow(AppIcon.Forward, "Page suivante", page < pages) { onPage(page + 1) }
    }
}
