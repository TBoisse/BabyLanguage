// One exercise of the training program at a time: reading, listening, speaking or writing. The server
// corrects, counts the attempts and gives the solution once they are used up.

package com.babylanguage.app.ui.screens

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.navigation.NavHostController
import com.babylanguage.app.Tab
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.ApiException
import com.babylanguage.app.data.Correction
import com.babylanguage.app.data.Exercise
import com.babylanguage.app.data.ExtractionDetail
import com.babylanguage.app.data.Part
import com.babylanguage.app.data.Recorder
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Speaker
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.openNextPart
import com.babylanguage.app.openTab
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.AnnotatedText
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Input
import com.babylanguage.app.ui.components.Loading
import com.babylanguage.app.ui.components.NoProfile
import com.babylanguage.app.ui.components.PartHeader
import com.babylanguage.app.ui.components.Shape8
import com.babylanguage.app.ui.components.WordMenu
import com.babylanguage.app.ui.components.rememberWordMenu
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody

private const val MAX_RECORDING_MS = 30_000L
private val EXERCISE_KEYBOARD = KeyboardOptions(KeyboardCapitalization.None, autoCorrectEnabled = false, imeAction = ImeAction.Done)

@Composable
fun ExerciseScreen(session: Session, nav: NavHostController, part: Part) {
    val profile = session.profile ?: return NoProfile { nav.openTab(Tab.Profile) }
    val scope = rememberCoroutineScope()
    val path = "/profiles/${profile.id}/program"
    var exercise by remember { mutableStateOf<Exercise?>(null) }
    var correction by remember { mutableStateOf<Correction?>(null) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    suspend fun load() {
        val next = Api.get<Exercise?>("$path/exercises/${part.key}")
        if (next == null) {
            nav.openNextPart(profile.id) // finished for today
        } else {
            correction = null
            exercise = next
        }
    }

    /** One request at a time, errors shown; an exercise already done elsewhere is skipped. */
    fun request(action: suspend () -> Unit) {
        if (busy) return
        busy = true
        error = null
        scope.launch {
            try {
                try {
                    action()
                } catch (e: ApiException) {
                    if (e.status != 409) throw e
                    load()
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                error = e.userMessage
            } finally {
                busy = false
            }
        }
    }
    LaunchedEffect(profile.id, part) { request { load() } }

    val current = exercise ?: return if (error != null) ErrorText(error) else Loading()
    val item = "$path/items/${current.itemId}"
    val over = correction?.attemptsLeft == 0

    fun check(answers: List<String>) = request {
        correction = Api.send<Correction>("$item/check", body = buildJsonObject {
            put("number", current.number)
            putJsonArray("answers") { answers.forEach { add(it) } }
        })
    }

    Column(Modifier.fillMaxSize()) {
        PartHeader(part.label, current.doneToday, current.quota) { nav.popBackStack() }
        key(current.itemId, current.number) {
            Column(
                Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(vertical = 24.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                when (part) {
                    Part.Reading -> Reading(profile.id, current)
                    Part.Listening -> Listening(session, current, busy, over, { error = it }, { check(listOf(it)) }) {
                        // Counted by the server too, whatever else is going on.
                        scope.launch {
                            runCatching { Api.call("$item/listens", "POST", buildJsonObject { put("number", current.number) }) }
                        }
                    }
                    Part.Speaking -> Speaking(current, busy, over, { error = it }) { recording ->
                        request {
                            val file = Api.FilePart("speech.m4a", recording.toRequestBody("audio/mp4".toMediaType()))
                            val form = Api.multipart("number" to current.number.toString(), "file" to file)
                            correction = Api.json.decodeFromString<Correction>(Api.call("$item/speech", "POST", multipart = form))
                        }
                    }
                    Part.Writing -> Writing(current, correction, busy, over, ::check)
                    Part.Vocabulary -> Unit // see StudyScreen
                }
                if (part != Part.Reading) Verdict(correction, current.attemptsLeft)
                ErrorText(error)
            }
        }
        if (part == Part.Reading) {
            Button(
                "Texte lu",
                {
                    request {
                        Api.call("$item/passes", "POST", buildJsonObject { put("number", current.number) })
                        load()
                    }
                },
                Modifier.fillMaxWidth().padding(vertical = 12.dp),
                enabled = !busy,
            )
        } else if (over) {
            Button("Suivant", { request { load() } }, Modifier.fillMaxWidth().padding(vertical = 12.dp), enabled = !busy)
        }
    }
}

@Composable
private fun Verdict(correction: Correction?, attemptsLeft: Int) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        fun attempts(n: Int) = "$n essai${if (n > 1) "s" else ""}"
        if (correction == null) {
            Text(attempts(attemptsLeft), color = Palette.muted, fontSize = 14.sp)
            return@Column
        }
        Text(
            when {
                correction.correct -> "Correct"
                correction.attemptsLeft > 0 -> "À revoir, encore ${attempts(correction.attemptsLeft)}"
                else -> "Solution"
            },
            color = if (correction.correct) Palette.accent else Palette.red,
            fontSize = 14.sp,
        )
        if (correction.pieces.isNotEmpty()) {
            Text(
                buildAnnotatedString {
                    correction.piecePairs().forEach { (text, ok) ->
                        when (ok) {
                            null -> append(text)
                            true -> withStyle(SpanStyle(color = Palette.accent)) { append(text) }
                            false -> withStyle(SpanStyle(color = Palette.red, textDecoration = TextDecoration.Underline)) { append(text) }
                        }
                    }
                },
                color = Palette.text,
                fontSize = 18.sp,
            )
        }
        if (!correction.correct && correction.transcript != null) {
            Text("Entendu : ${correction.transcript}", color = Palette.muted, fontSize = 14.sp)
        }
    }
}

@Composable
private fun Reading(profileId: Int, exercise: Exercise) {
    var detail by remember { mutableStateOf<ExtractionDetail?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(exercise.extractionId) {
        try {
            detail = Api.get<ExtractionDetail>("/extractions/${exercise.extractionId}")
        } catch (e: ApiException) {
            error = e.userMessage
        }
    }
    val menu = rememberWordMenu { updated ->
        detail = detail?.let { d -> d.copy(words = d.words.map { if (it.lemmaId == updated.lemmaId) updated else it }) }
    }
    Text(exercise.title.orEmpty(), color = Palette.text, fontSize = 16.sp)
    ErrorText(error ?: menu.error)
    detail?.let { AnnotatedText(it) { word -> menu.open(word, withInfo = true) } }
    WordMenu(menu, profileId)
}

@Composable
private fun Listening(
    session: Session,
    exercise: Exercise,
    busy: Boolean,
    over: Boolean,
    onError: (String?) -> Unit,
    onAnswer: (String) -> Unit,
    onListened: () -> Unit,
) {
    val context = LocalContext.current
    val language = session.profile?.sourceLang.orEmpty()
    val speaker = remember { Speaker(context, language) }
    DisposableEffect(speaker) { onDispose { speaker.release() } }
    var left by remember { mutableStateOf(exercise.listensLeft) }
    var answer by remember { mutableStateOf("") }

    fun listen() {
        val problem = speaker.speak(
            exercise.sentence.orEmpty(),
            onStart = { // counted only if it is really played
                left -= 1
                onListened()
            },
            onError = { onError("Lecture impossible") },
        )
        onError(if (problem == Speaker.NO_VOICE) "Aucune voix en ${session.languageName(language).lowercase()} sur cet appareil" else problem)
    }

    if (!over) Button("Écouter ($left)", ::listen, Modifier.fillMaxWidth(), ghost = true, enabled = left > 0)
    Input(answer, { if (!over) answer = it.take(1000) }, "Écrire la phrase entendue", singleLine = false, keyboardOptions = EXERCISE_KEYBOARD)
    if (!over) Button("Vérifier", { onAnswer(answer) }, Modifier.fillMaxWidth(), enabled = !busy && answer.isNotBlank())
}

@Composable
private fun Speaking(exercise: Exercise, busy: Boolean, over: Boolean, onError: (String?) -> Unit, onRecorded: (ByteArray) -> Unit) {
    val context = LocalContext.current
    val recorder = remember { Recorder(context) }
    var recording by remember { mutableStateOf(false) }
    var tried by remember { mutableStateOf(false) }
    DisposableEffect(recorder) { onDispose { recorder.cancel() } }

    fun start() {
        onError(null)
        try {
            recorder.start()
            recording = true
        } catch (e: ApiException) {
            onError(e.userMessage)
        }
    }

    fun stop() {
        recording = false
        tried = true
        val data = recorder.stop()
        if (data == null) onError("Enregistrement trop court") else onRecorded(data)
    }

    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) start() else onError("Accès au micro refusé")
    }
    LaunchedEffect(recording) {
        if (recording) {
            delay(MAX_RECORDING_MS)
            stop()
        }
    }

    Text(exercise.sentence.orEmpty(), color = Palette.text, fontSize = 24.sp, lineHeight = 36.sp)
    if (over) return
    Button(
        when {
            recording -> "Arrêter"
            busy -> "Analyse…"
            tried -> "Recommencer"
            else -> "Enregistrer"
        },
        {
            when {
                recording -> stop()
                ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED -> start()
                else -> permission.launch(Manifest.permission.RECORD_AUDIO)
            }
        },
        Modifier.fillMaxWidth(),
        ghost = true,
        enabled = recording || !busy,
    )
}

/** Text around the blanks cut into pieces that can wrap: words, or characters without spaces (Japanese). */
private fun wrappable(text: String, spaced: Boolean): List<String> =
    if (spaced) text.trim().split(Regex("\\s+")).filter { it.isNotEmpty() } else text.map { it.toString() }

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Writing(exercise: Exercise, correction: Correction?, busy: Boolean, over: Boolean, onAnswer: (List<String>) -> Unit) {
    val count = exercise.parts.size - 1
    var answers by remember { mutableStateOf(List(count) { "" }) }
    val complete = answers.all { it.isNotBlank() }
    val submit = { if (complete && !busy && !over) onAnswer(answers) }
    val spaced = exercise.parts.any { part -> part.any(Char::isWhitespace) }

    FlowRow(
        horizontalArrangement = Arrangement.spacedBy(if (spaced) 6.dp else 0.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        itemVerticalAlignment = Alignment.CenterVertically,
    ) {
        exercise.parts.forEachIndexed { i, part ->
            wrappable(part, spaced).forEach { Text(it, color = Palette.text, fontSize = 24.sp) }
            if (i < count) {
                val ok = correction?.blanks?.getOrNull(i)
                Blank(answers[i], ok, i + 1, last = i == count - 1, enabled = !over, onDone = submit) { value ->
                    answers = answers.toMutableList().also { it[i] = value.take(100) }
                }
            }
        }
    }
    if (exercise.hints.any { it != null }) {
        Text(exercise.hints.joinToString(" · ") { it ?: "—" }, color = Palette.muted)
    }
    if (!over) Button("Vérifier", { submit() }, Modifier.fillMaxWidth(), enabled = complete && !busy)
}

@Composable
private fun Blank(value: String, ok: Boolean?, number: Int, last: Boolean, enabled: Boolean, onDone: () -> Unit, onChange: (String) -> Unit) {
    val color: Color = when (ok) {
        null -> Palette.text
        true -> Palette.accent
        false -> Palette.red
    }
    BasicTextField(
        value,
        onChange,
        Modifier.width(120.dp).semantics { contentDescription = "Mot manquant $number" },
        enabled = enabled,
        singleLine = true,
        textStyle = TextStyle(color = color, fontSize = 20.sp),
        cursorBrush = SolidColor(Palette.accent),
        keyboardOptions = EXERCISE_KEYBOARD.copy(imeAction = if (last) ImeAction.Done else ImeAction.Next),
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        decorationBox = { inner ->
            Box(
                Modifier
                    .background(Palette.surface, Shape8)
                    .border(1.dp, if (ok == null) Palette.line else color, Shape8)
                    .padding(horizontal = 8.dp, vertical = 6.dp),
            ) { inner() }
        },
    )
}
