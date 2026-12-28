// Extraction: from a text, a YouTube link, a video or images of the phone, plus history.

package com.babylanguage.app.ui.screens

import android.content.ActivityNotFoundException
import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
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
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.Tab
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.ApiException
import com.babylanguage.app.data.Extraction
import com.babylanguage.app.data.Images
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.openExtraction
import com.babylanguage.app.openTab
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.Chip
import com.babylanguage.app.ui.components.Empty
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.ImageList
import com.babylanguage.app.ui.components.Input
import com.babylanguage.app.ui.components.NoProfile
import com.babylanguage.app.ui.components.Shape8
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import java.net.URLEncoder

private val SOURCE_LABELS = mapOf("text" to "Texte", "youtube" to "YouTube", "video" to "Vidéo", "images" to "Images")
private const val MAX_IMAGES = 50 // same limit as the server

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun ExtractScreen(session: Session, nav: NavHostController) {
    val profile = session.profile ?: return NoProfile { nav.openTab(Tab.Profile) }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var mode by rememberSaveable { mutableStateOf("text") }
    var text by rememberSaveable { mutableStateOf("") }
    var url by rememberSaveable { mutableStateOf("") }
    var title by rememberSaveable { mutableStateOf("") }
    var images by rememberSaveable { mutableStateOf(emptyList<Uri>()) } // in reading order
    var photo by rememberSaveable { mutableStateOf<Uri?>(null) } // being taken by the camera app
    var busy by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var history by remember { mutableStateOf<List<Extraction>>(emptyList()) }
    // Multiple selection of the history (null = not selecting); deletion in two steps.
    var selected by remember { mutableStateOf<Set<Int>?>(null) }
    var confirmDelete by remember { mutableStateOf(false) }

    fun loadHistory() = scope.launch {
        runCatching { history = Api.get<List<Extraction>>("/profiles/${profile.id}/extractions") }
    }
    LaunchedEffect(profile.id) { loadHistory() }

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
        val (name, size) = fileInfo(context, uri)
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

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> uri?.let(::extractVideo) }

    fun addImages(added: List<Uri>) {
        val all = (images + added).distinct()
        images = all.take(MAX_IMAGES)
        error = if (all.size > MAX_IMAGES) "$MAX_IMAGES images au maximum" else null
    }

    fun extractImages() = launchExtraction("Envoi…") {
        val files = images.map { uri ->
            val (name, size) = fileInfo(context, uri)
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

    fun stopSelecting() {
        selected = null
        confirmDelete = false
    }

    fun toggle(e: Extraction) {
        if (e.inProgress) return
        val current = selected.orEmpty()
        selected = if (e.id in current) current - e.id else current + e.id
        confirmDelete = false
    }

    fun deleteSelected() {
        val ids = selected?.takeIf { it.isNotEmpty() } ?: return
        if (!confirmDelete) {
            confirmDelete = true
            return
        }
        scope.launch {
            try {
                Api.call("/profiles/${profile.id}/extractions/delete", "POST", buildJsonObject { putJsonArray("ids") { ids.forEach { add(it) } } })
                stopSelecting()
                loadHistory()
            } catch (e: Exception) {
                error = e.userMessage
            }
        }
    }

    LazyColumn(Modifier.fillMaxSize()) {
        item {
            Column(Modifier.padding(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    SOURCE_LABELS.forEach { (value, label) -> Chip(label, mode == value) { mode = value } }
                }
                Input(title, { title = it.take(255) }, "Titre (facultatif)")
                when (mode) {
                    "text" -> {
                        val language = session.languages[profile.sourceLang]?.name?.lowercase().orEmpty()
                        Input(text, { text = it }, "Coller un texte en $language", singleLine = false, minLines = 7, maxLines = 10)
                        Button(busy ?: "Extraire", { extractText() }, Modifier.fillMaxWidth(), enabled = busy == null && text.isNotBlank())
                    }
                    "youtube" -> {
                        Input(url, { url = it }, "https://www.youtube.com/watch?v=…", keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri))
                        Text("Sous-titres utilisés si disponibles, sinon transcription automatique.", color = Palette.muted, fontSize = 12.sp)
                        Button(busy ?: "Extraire", { extractYoutube() }, Modifier.fillMaxWidth(), enabled = busy == null && url.isNotBlank())
                    }
                    "images" -> {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(
                                "Choisir",
                                { imagePicker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
                                Modifier.weight(1f),
                                ghost = true,
                                enabled = busy == null,
                            )
                            Button("Photographier", { takePhoto() }, Modifier.weight(1f), ghost = true, enabled = busy == null)
                        }
                        ImageList(images, enabled = busy == null) { images = it }
                        Button(busy ?: "Extraire", { extractImages() }, Modifier.fillMaxWidth(), enabled = busy == null && images.isNotEmpty())
                    }
                    else -> Button(
                        busy ?: "Choisir une vidéo",
                        { picker.launch(arrayOf("video/*", "audio/*")) },
                        Modifier.fillMaxWidth(),
                        enabled = busy == null,
                    )
                }
                ErrorText(error)
                if (history.isNotEmpty()) {
                    Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(20.dp, Alignment.End)) {
                        val selection = selected
                        if (selection != null) {
                            Text("Annuler", color = Palette.muted, modifier = Modifier.clickable { stopSelecting() })
                            Text(
                                when {
                                    confirmDelete -> "Confirmer la suppression"
                                    selection.isNotEmpty() -> "Supprimer (${selection.size})"
                                    else -> "Supprimer"
                                },
                                color = when {
                                    confirmDelete -> Palette.red
                                    selection.isNotEmpty() -> Palette.text
                                    else -> Palette.faint
                                },
                                modifier = Modifier.clickable(enabled = selection.isNotEmpty()) { deleteSelected() },
                            )
                        } else {
                            Text("Sélectionner", color = Palette.muted, modifier = Modifier.clickable { selected = emptySet() })
                        }
                    }
                }
            }
        }
        items(history, key = { it.id }) { item ->
            val selection = selected
            val isSelected = selection?.contains(item.id) == true
            Row(
                Modifier
                    .fillMaxWidth()
                    .clip(Shape8)
                    .background(if (isSelected) Palette.surface else Color.Transparent)
                    .combinedClickable(
                        onClick = { if (selection != null) toggle(item) else nav.openExtraction(item.id) },
                        onLongClick = {
                            if (selection != null) toggle(item) else if (!item.inProgress) selected = setOf(item.id)
                        },
                    )
                    .padding(horizontal = 4.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (selection != null) {
                    Box(
                        Modifier
                            .size(18.dp)
                            .alpha(if (item.inProgress) 0.3f else 1f)
                            .background(if (isSelected) Palette.accent else Color.Transparent, RoundedCornerShape(4.dp))
                            .border(2.dp, if (isSelected) Palette.accent else Palette.faint, RoundedCornerShape(4.dp)),
                    )
                }
                Text(SOURCE_LABELS[item.sourceType].orEmpty().uppercase(), color = Palette.faint, fontSize = 11.sp, modifier = Modifier.width(60.dp))
                Text(item.title, color = Palette.text, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                when (item.status) {
                    "done" -> Text("${item.wordCount}", color = Palette.muted)
                    "failed" -> Text("Échec", color = Palette.red, fontSize = 12.sp)
                    else -> Text("En cours", color = Palette.yellow, fontSize = 12.sp)
                }
            }
        }
        if (history.isEmpty()) item { Empty("Aucune extraction.") }
    }
}

/** Display name and size of a picked document (size null when the provider does not know it). */
private fun fileInfo(context: Context, uri: Uri): Pair<String, Long?> {
    context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { cursor ->
        if (cursor.moveToFirst()) {
            val name = cursor.getString(0) ?: "fichier"
            val size = if (cursor.isNull(1)) null else cursor.getLong(1)
            return name to size
        }
    }
    return (uri.lastPathSegment ?: "fichier") to null
}
