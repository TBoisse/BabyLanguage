// Extraction: library of the previous ones, then a text, a YouTube link, a video or images of the phone.

package com.babylanguage.app.ui.screens

import android.content.ActivityNotFoundException
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.Tab
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.ApiException
import com.babylanguage.app.data.Extraction
import com.babylanguage.app.data.Images
import com.babylanguage.app.data.Library
import com.babylanguage.app.data.Profile
import com.babylanguage.app.data.Sample
import com.babylanguage.app.data.Samples
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.fileInfo
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.openExtraction
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.AppIcon
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.Check
import com.babylanguage.app.ui.components.ConfirmDialog
import com.babylanguage.app.ui.components.Confirmation
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.ImageList
import com.babylanguage.app.ui.components.Input
import com.babylanguage.app.ui.components.LibraryFilters
import com.babylanguage.app.ui.components.LineIcon
import com.babylanguage.app.ui.components.Logo
import com.babylanguage.app.ui.components.PageTitle
import com.babylanguage.app.ui.components.Pager
import com.babylanguage.app.ui.components.SEARCH_DELAY
import com.babylanguage.app.ui.components.SOURCE_LABELS
import com.babylanguage.app.ui.components.libraryParams
import java.net.URLEncoder
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import okhttp3.MediaType.Companion.toMediaTypeOrNull

private const val MAX_IMAGES = 50 // same limit as the server

@Composable
fun ExtractScreen(session: Session, nav: NavHostController) {
    val profile = session.profile ?: return
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var mode by rememberSaveable { mutableStateOf("text") }
    var text by rememberSaveable { mutableStateOf("") }
    var url by rememberSaveable { mutableStateOf("") }
    var title by rememberSaveable { mutableStateOf("") }
    var images by rememberSaveable { mutableStateOf(emptyList<Uri>()) } // in reading order
    var video by rememberSaveable { mutableStateOf<Uri?>(null) }
    var photo by rememberSaveable { mutableStateOf<Uri?>(null) } // being taken by the camera app
    var busy by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    fun customTitle() = title.trim().takeIf { it.isNotEmpty() }

    fun launchExtraction(label: String, action: suspend () -> Extraction) {
        busy = label
        error = null
        scope.launch {
            try {
                val extraction = action()
                title = ""
                nav.openExtraction(extraction.id)
            } catch (e: Exception) {
                error = e.userMessage
            } finally {
                busy = null
            }
        }
    }

    fun extractText() = launchExtraction("Extraction…") {
        Api.send<Extraction>("/profiles/${profile.id}/extractions/text", body = buildJsonObject {
            put("text", text)
            put("title", customTitle()?.let { JsonPrimitive(it) } ?: JsonNull)
        })
    }

    fun extractYoutube() = launchExtraction("Extraction…") {
        Api.send<Extraction>("/profiles/${profile.id}/extractions/youtube", body = buildJsonObject {
            put("url", url.trim())
            put("title", customTitle()?.let { JsonPrimitive(it) } ?: JsonNull)
        })
    }

    fun extractVideo(uri: Uri) = launchExtraction("Envoi…") {
        val (name, size) = fileInfo(context.contentResolver, uri)
        val newTitle = customTitle()
        // Already processed (same name, same size): open the result without uploading again.
        if (size != null) {
            val existing = try {
                Api.get<Extraction>("/profiles/${profile.id}/extractions/video?name=${URLEncoder.encode(name, "UTF-8")}&size=$size")
            } catch (e: ApiException) {
                if (e.status != 404) throw e
                null
            }
            if (existing != null) {
                return@launchExtraction if (newTitle != null) {
                    Api.send<Extraction>("/extractions/${existing.id}", "PATCH", buildJsonObject { put("title", newTitle) })
                } else {
                    existing
                }
            }
        }
        val type = (context.contentResolver.getType(uri) ?: "video/mp4").toMediaTypeOrNull()
        val file = Api.FilePart(name, Api.uriBody(context.contentResolver, uri, type, size))
        val form = if (newTitle != null) Api.multipart("title" to newTitle, "file" to file) else Api.multipart("file" to file)
        Api.json.decodeFromString<Extraction>(Api.call("/profiles/${profile.id}/extractions/video", "POST", multipart = form))
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) video = uri }

    fun addImages(added: List<Uri>) {
        val all = (images + added).distinct()
        images = all.take(MAX_IMAGES)
        error = if (all.size > MAX_IMAGES) "$MAX_IMAGES images au maximum" else null
    }

    fun extractImages() = launchExtraction("Envoi…") {
        val files = images.map { uri ->
            val (name, size) = fileInfo(context.contentResolver, uri)
            "files" to Images.filePart(context.contentResolver, uri, name, size)
        }
        val form = Api.multipart(*listOfNotNull(customTitle()?.let { "title" to it }).toTypedArray(), *files.toTypedArray())
        val extraction = Api.json.decodeFromString<Extraction>(Api.call("/profiles/${profile.id}/extractions/images", "POST", multipart = form))
        images = emptyList()
        extraction
    }

    val imagePicker = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(MAX_IMAGES)) { addImages(it) }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { taken ->
        photo?.takeIf { taken }?.let { addImages(listOf(it)) }
        photo = null
    }

    fun takePhoto() {
        try {
            val target = Images.newPhoto(context)
            photo = target
            camera.launch(target)
        } catch (_: ActivityNotFoundException) {
            error = "Aucun appareil photo sur cet appareil"
        }
    }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
        val language = session.languageName(profile.sourceLang).lowercase()
        Logo()
        Header(language)
        Library(profile.id, onOpen = { nav.openExtraction(it) })
        OfferedTexts(profile.id, busy) { sample ->
            launchExtraction("Extraction…") { Api.send<Extraction>("/profiles/${profile.id}/samples/${sample.key}") }
        }
        Column(Modifier.padding(top = 32.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            SourceTabs(mode) { mode = it }
            Input(title, { title = it.take(255) }, "Titre (facultatif)")
            val submit = Modifier.align(Alignment.End)
            when (mode) {
                "text" -> {
                    Input(text, { text = it }, "Coller un texte en $language", singleLine = false, minLines = 10, maxLines = 10)
                    Button(busy ?: "Extraire", { extractText() }, submit, enabled = busy == null && text.isNotBlank())
                }
                "youtube" -> {
                    Input(url, { url = it }, "https://www.youtube.com/watch?v=…", keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri))
                    Text("Sous-titres utilisés si disponibles, sinon transcription automatique.", color = Palette.faint, fontSize = 12.sp)
                    Button(busy ?: "Extraire", { extractYoutube() }, submit, enabled = busy == null && url.isNotBlank())
                }
                "video" -> {
                    Button("Choisir une vidéo", { picker.launch(arrayOf("video/*", "audio/*")) }, Modifier.fillMaxWidth(), ghost = true, enabled = busy == null)
                    video?.let { uri ->
                        val name = remember(uri) { runCatching { fileInfo(context.contentResolver, uri).first }.getOrDefault("") }
                        Text(name, color = Palette.text, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    Button(busy ?: "Extraire", { video?.let(::extractVideo) }, submit, enabled = busy == null && video != null)
                }
                "images" -> {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            "Choisir des images",
                            { imagePicker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
                            Modifier.weight(1f),
                            ghost = true,
                            enabled = busy == null,
                        )
                        Button("Prendre une photo", { takePhoto() }, Modifier.weight(1f), ghost = true, enabled = busy == null)
                    }
                    ImageList(images, enabled = busy == null) { images = it }
                    Button(busy ?: "Extraire", { extractImages() }, submit, enabled = busy == null && images.isNotEmpty())
                }
            }
            ErrorText(error)
        }
    }
}

@Composable
private fun Header(language: String) {
    val steps = listOf(
        "Donnez une source" to "Texte, lien YouTube, vidéo ou images, en $language.",
        "Les mots sont relevés" to "Noms, verbes, adjectifs et adverbes, à leur forme de base.",
        "Retrouvez-les" to "Traduits et comptés dans votre vocabulaire.",
    )
    PageTitle("Du texte au vocabulaire")
    Column(Modifier.padding(top = 24.dp, bottom = 32.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        steps.forEachIndexed { i, (name, text) ->
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("${i + 1}", color = Palette.accent, fontSize = 40.sp, lineHeight = 40.sp, letterSpacing = (-2).sp, fontWeight = FontWeight.ExtraBold)
                Column {
                    Text(name, color = Palette.text, fontWeight = FontWeight.SemiBold)
                    Text(text, color = Palette.muted, fontSize = 14.sp)
                }
            }
        }
    }
}

/** Texts written for beginners: read here, they become normal extractions once extracted. */
@Composable
private fun OfferedTexts(profileId: Int, busy: String?, onExtract: (Sample) -> Unit) {
    val scope = rememberCoroutineScope()
    var samples by remember(profileId) { mutableStateOf<Samples?>(null) }
    var open by rememberSaveable(profileId) { mutableStateOf(emptyList<String>()) }
    var asked by remember { mutableStateOf<Confirmation?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(profileId) {
        // Only an offer: nothing is shown when it cannot be loaded.
        runCatching { samples = Api.get<Samples>("/profiles/$profileId/samples") }
    }

    fun delete(sample: Sample) {
        asked = Confirmation("Supprimer ce texte ?", "Il ne vous sera plus proposé.", "Supprimer le texte", "Garder le texte") {
            scope.launch {
                try {
                    Api.call("/profiles/$profileId/samples/${sample.key}", "DELETE")
                    samples = samples?.let { it.copy(items = it.items - sample) }
                    error = null
                } catch (e: ApiException) {
                    error = e.userMessage
                }
            }
        }
    }

    ConfirmDialog(asked) { asked = null }
    val offered = samples?.takeIf { it.items.isNotEmpty() } ?: return
    Column(Modifier.padding(top = 32.dp)) {
        Text(
            buildAnnotatedString {
                append("Textes proposés ")
                withStyle(SpanStyle(color = Palette.faint, fontWeight = FontWeight.Normal)) { append("niveau ${offered.level}") }
            },
            color = Palette.text,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(bottom = 8.dp).semantics { heading() },
        )
        ErrorText(error)
        HorizontalDivider(color = Palette.line)
        offered.items.forEach { sample ->
            val shown = sample.key in open
            Row(
                Modifier
                    .fillMaxWidth()
                    .clickable(onClickLabel = if (shown) "Replier" else "Lire") { open = if (shown) open - sample.key else open + sample.key }
                    .padding(horizontal = 8.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text(sample.title, color = Palette.text, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                Text("${sample.words} mots", color = Palette.muted, fontSize = 14.sp)
                Box(Modifier.rotate(if (shown) 180f else 0f)) { LineIcon(AppIcon.Down, Palette.muted, 20.dp) }
            }
            if (shown) {
                Column(Modifier.padding(start = 8.dp, end = 8.dp, top = 8.dp, bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(24.dp)) {
                    Text(sample.text, color = Palette.text, lineHeight = 26.sp)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(busy ?: "Extraire", { onExtract(sample) }, enabled = busy == null)
                        Button("Supprimer", { delete(sample) }, ghost = true, enabled = busy == null)
                    }
                }
            }
            HorizontalDivider(color = Palette.line)
        }
    }
}

/** Tabs underlined, on a line as wide as the page. */
@Composable
private fun SourceTabs(selected: String, onSelect: (String) -> Unit) {
    fun Modifier.underline(color: Color, height: Dp) = drawBehind {
        drawRect(color, Offset(0f, size.height - height.toPx()), Size(size.width, height.toPx()))
    }
    Row(Modifier.fillMaxWidth().underline(Palette.line, 1.dp), horizontalArrangement = Arrangement.spacedBy(24.dp)) {
        SOURCE_LABELS.forEach { (value, label) ->
            val active = value == selected
            Box(
                Modifier
                    .height(44.dp)
                    .selectable(active, role = Role.Tab) { onSelect(value) }
                    .underline(if (active) Palette.accent else Color.Transparent, 2.dp),
                contentAlignment = Alignment.Center,
            ) { Text(label, color = if (active) Palette.accent else Palette.muted, fontSize = 14.sp) }
        }
    }
}

/** Previous extractions: search, filter by source, pages, multiple selection then deletion. */
@Composable
private fun Library(profileId: Int, onOpen: (Int) -> Unit) {
    val scope = rememberCoroutineScope()
    var query by rememberSaveable { mutableStateOf("") }
    var source by rememberSaveable { mutableStateOf("") }
    var page by rememberSaveable { mutableIntStateOf(1) }
    var typing by remember { mutableStateOf(false) } // the search waits for a pause
    var library by remember(profileId) { mutableStateOf<Library?>(null) }
    var selected by remember { mutableStateOf<Set<Int>?>(null) } // null = not selecting
    var asked by remember { mutableStateOf<Confirmation?>(null) }
    var error by remember { mutableStateOf<String?>(null) }

    suspend fun load() {
        val params = libraryParams(query, source, page)
        try {
            library = Api.get<Library>("/profiles/$profileId/library?$params")
            error = null
            selected = null // the selection is about the page displayed
        } catch (e: ApiException) {
            error = e.userMessage
        }
    }
    LaunchedEffect(profileId, source, query, page, typing) {
        if (typing) delay(SEARCH_DELAY)
        load()
    }

    fun toggle(e: Extraction) {
        if (e.inProgress) return
        val current = selected.orEmpty()
        selected = if (e.id in current) current - e.id else current + e.id
    }

    fun deleteSelected() {
        val ids = selected?.takeIf { it.isNotEmpty() } ?: return
        val n = ids.size
        asked = Confirmation(
            if (n > 1) "Supprimer ces $n extractions ?" else "Supprimer cette extraction ?",
            "Les rencontres de leurs mots seront retirées de votre vocabulaire.",
            if (n > 1) "Supprimer les $n extractions" else "Supprimer l'extraction",
            if (n > 1) "Garder les extractions" else "Garder l'extraction",
        ) {
            scope.launch {
                try {
                    Api.call("/profiles/$profileId/extractions/delete", "POST", buildJsonObject { putJsonArray("ids") { ids.forEach { add(it) } } })
                    load()
                } catch (e: ApiException) {
                    error = e.userMessage
                }
            }
        }
    }

    ConfirmDialog(asked) { asked = null }
    Column {
        val current = library ?: return@Column ErrorText(error)
        val filtered = query.isNotBlank() || source.isNotEmpty()
        // Kept while something is typed, even if it is erased.
        if (current.items.isNotEmpty() || filtered || typing) {
            LibraryFilters(query, source, onDone = { typing = false }) { newQuery, newSource ->
                typing = newQuery != query
                query = newQuery
                source = newSource
                page = 1
            }
        }
        if (current.items.isNotEmpty()) {
            Row(Modifier.fillMaxWidth().padding(bottom = 8.dp).heightIn(min = 44.dp), verticalAlignment = Alignment.CenterVertically) {
                Pager(current.page, current.pages) {
                    typing = false
                    page = it
                }
                Spacer(Modifier.weight(1f))
                SelectionActions(selected, onStart = { selected = emptySet() }, onCancel = { selected = null }, onDelete = ::deleteSelected)
            }
        }
        ErrorText(error)
        HorizontalDivider(color = Palette.line)
        current.items.forEach { item ->
            LibraryRow(item, selected, onToggle = { toggle(item) }, onOpen = { onOpen(item.id) })
            HorizontalDivider(color = Palette.line)
        }
        if (current.items.isEmpty()) {
            Text(
                if (filtered) "Aucune extraction trouvée." else "Aucune extraction.",
                color = Palette.faint,
                fontSize = 14.sp,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().padding(vertical = 24.dp),
            )
        }
    }
}

@Composable
private fun SelectionActions(selected: Set<Int>?, onStart: () -> Unit, onCancel: () -> Unit, onDelete: () -> Unit) {
    @Composable
    fun Action(label: String, color: Color = Palette.muted, enabled: Boolean = true, onClick: () -> Unit) {
        Text(label, color = color, fontSize = 14.sp, modifier = Modifier.clickable(enabled, onClick = onClick).padding(vertical = 12.dp))
    }
    Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        if (selected == null) {
            Action("Sélectionner", onClick = onStart)
        } else {
            Action("Annuler", onClick = onCancel)
            when {
                selected.isEmpty() -> Action("Supprimer", Palette.slot, enabled = false, onClick = onDelete)
                else -> Action("Supprimer (${selected.size})", Palette.text, onClick = onDelete)
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun LibraryRow(item: Extraction, selected: Set<Int>?, onToggle: () -> Unit, onOpen: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .combinedClickable(onLongClick = onToggle, onClick = if (selected != null) onToggle else onOpen)
            .padding(horizontal = 8.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (selected != null) Check(item.id in selected, enabled = !item.inProgress)
        Text(SOURCE_LABELS[item.sourceType].orEmpty(), color = Palette.faint, fontSize = 14.sp, modifier = Modifier.width(72.dp))
        Text(item.title, color = Palette.text, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        when (item.status) {
            "done" -> Text("${item.wordCount} mot${if (item.wordCount > 1) "s" else ""}", color = Palette.muted, fontSize = 14.sp)
            "failed" -> Text("Échec", color = Palette.red, fontSize = 14.sp)
            else -> Text("En cours", color = Palette.yellow, fontSize = 14.sp)
        }
    }
}
