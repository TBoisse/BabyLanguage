// One exercise of the training program at a time: reading, listening, speaking or writing. The server
// corrects, counts the attempts and gives the solution once they are used up.

package com.babylanguage.app.ui.screens

import android.Manifest
import android.content.pm.PackageManager
import android.media.MediaPlayer
import android.os.SystemClock
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentHeight
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.navigation.NavHostController
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.ApiException
import com.babylanguage.app.data.Correction
import com.babylanguage.app.data.Exercise
import com.babylanguage.app.data.ExtractionDetail
import com.babylanguage.app.data.Part
import com.babylanguage.app.data.Recorder
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Speaker
import com.babylanguage.app.data.VoiceDetector
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.openTraining
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.AnnotatedText
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Input
import com.babylanguage.app.ui.components.LOADING_DOTS
import com.babylanguage.app.ui.components.Logo
import com.babylanguage.app.ui.components.PageLoading
import com.babylanguage.app.ui.components.PartHeader
import com.babylanguage.app.ui.components.Shape8
import com.babylanguage.app.ui.components.WordMenu
import com.babylanguage.app.ui.components.rememberWordMenu
import java.io.File
import java.util.Locale
import kotlin.math.ceil
import kotlin.math.sqrt
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.asRequestBody

private const val MAX_RECORDING_MS = 30_000L
private const val SILENCE_MS = 1_300L // stops the recording once a voice was heard
private const val TICK_MS = 50L
private const val LOADING_STEP_MS = 500L // of the dots, before the first playback
private const val BARS = 48
private val EXERCISE_KEYBOARD = KeyboardOptions(KeyboardCapitalization.None, autoCorrectEnabled = false, imeAction = ImeAction.Done)

@Composable
fun ExerciseScreen(session: Session, nav: NavHostController, part: Part) {
    val profile = session.profile ?: return
    val scope = rememberCoroutineScope()
    val path = "/profiles/${profile.id}/program"
    var exercise by remember { mutableStateOf<Exercise?>(null) }
    var correction by remember { mutableStateOf<Correction?>(null) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    suspend fun load() {
        val next = Api.get<Exercise?>("$path/exercises/${part.key}")
        if (next == null) {
            nav.openTraining() // finished for today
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

    val current = exercise ?: return PageLoading(error)
    val item = "$path/items/${current.itemId}"
    val over = correction?.attemptsLeft == 0

    fun check(answers: List<String>) = request {
        correction = Api.send<Correction>("$item/check", body = buildJsonObject {
            put("number", current.number)
            putJsonArray("answers") { answers.forEach { add(it) } }
        })
    }

    key(current.itemId, current.number) {
        var textShown by remember { mutableStateOf(false) } // reading: nothing to confirm before
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
            Logo()
            PartHeader(part.label, current.doneToday, current.quota) { nav.openTraining() }
            Column(Modifier.fillMaxWidth().padding(top = 24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                when (part) {
                    Part.Reading -> Reading(profile.id, current) { textShown = true }
                    Part.Listening -> Listening(session, current, busy, over, { error = it }, { check(listOf(it)) }) {
                        // Counted by the server too, whatever else is going on.
                        scope.launch {
                            runCatching { Api.call("$item/listens", "POST", buildJsonObject { put("number", current.number) }) }
                        }
                    }
                    Part.Speaking -> Speaking(current, correction, busy, over, { error = it }) { recording ->
                        request {
                            val file = Api.FilePart("speech.m4a", recording.asRequestBody("audio/mp4".toMediaType()))
                            val form = Api.multipart("number" to current.number.toString(), "file" to file)
                            correction = Api.json.decodeFromString<Correction>(Api.call("$item/speech", "POST", multipart = form))
                        }
                    }
                    Part.Writing -> if (!over) Writing(current, correction, busy, ::check) // then the solution, underneath
                    Part.Vocabulary -> Unit // see StudyScreen
                }
                if (part != Part.Reading) Verdict(correction, current.attemptsLeft)
                ErrorText(error)
                if (part == Part.Reading) {
                    if (textShown) Button(
                        "Passage lu",
                        {
                            request {
                                Api.call("$item/passes", "POST", buildJsonObject { put("number", current.number) })
                                load()
                            }
                        },
                        Modifier.fillMaxWidth(),
                        enabled = !busy,
                    )
                } else if (over) {
                    Button("Suivant", { request { load() } }, Modifier.fillMaxWidth(), enabled = !busy)
                }
            }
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
            Text("Entendu : ${correction.transcript.ifEmpty { "rien" }}", color = Palette.muted, fontSize = 14.sp)
        }
    }
}

@Composable
private fun Reading(profileId: Int, exercise: Exercise, onShown: () -> Unit) {
    var detail by remember { mutableStateOf<ExtractionDetail?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(exercise.extractionId) {
        try {
            // The states of the words come from the extraction, the section to read from the exercise.
            detail = Api.get<ExtractionDetail>("/extractions/${exercise.extractionId}").copy(segments = exercise.segments, rubies = exercise.rubies)
            onShown()
        } catch (e: ApiException) {
            error = e.userMessage
        }
    }
    val menu = rememberWordMenu { updated ->
        detail = detail?.let { d -> d.copy(words = d.words.map { if (it.lemmaId == updated.lemmaId) updated else it }) }
    }
    Text(exercise.title.orEmpty(), color = Palette.text, fontWeight = FontWeight.Medium)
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
    var loaded by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf<Int?>(null) } // green dots

    fun show(problem: String?) =
        onError(if (problem == Speaker.NO_VOICE) "Aucune voix en ${session.languageName(language).lowercase()} sur cet appareil" else problem)

    fun play() = show(
        speaker.speak(
            exercise.sentence.orEmpty(),
            onStart = { // counted only if it is really played
                left -= 1
                onListened()
            },
            onError = { onError("Lecture impossible") },
        ),
    )

    // First playback: three dots turn green one after the other while the voice loads, then it is read.
    fun listen() {
        if (loading != null) return
        if (loaded) return play()
        val problem = speaker.warmUp()
        show(problem)
        if (problem == null) loading = 0
    }
    if (loading != null && !over) { // answered meanwhile: nothing is read
        LaunchedEffect(Unit) {
            for (green in 1..LOADING_DOTS) {
                delay(LOADING_STEP_MS)
                loading = green
            }
            delay(LOADING_STEP_MS)
            loading = null
            loaded = true
            play()
        }
    }

    if (!over) Button("Écouter ($left)", ::listen, Modifier.fillMaxWidth(), ghost = true, enabled = left > 0, loading = loading)
    Input(answer, { if (!over) answer = it.take(1000) }, "Écrire la phrase entendue", singleLine = false, keyboardOptions = EXERCISE_KEYBOARD)
    if (!over) Button("Vérifier", { onAnswer(answer) }, Modifier.fillMaxWidth(), enabled = !busy && answer.isNotBlank())
}

/** Recording not sent yet, with its levels summed up in the bars. */
private class Take(val file: File, val levels: List<Float>, val duration: Long, val heard: Boolean)

/** Recorded, stopped by a silence, then played again, deleted or sent; kept when sending fails. */
@Composable
private fun Speaking(
    exercise: Exercise,
    correction: Correction?,
    busy: Boolean,
    over: Boolean,
    onError: (String?) -> Unit,
    onSend: (File) -> Unit,
) {
    val context = LocalContext.current
    val recorder = remember { Recorder(context) }
    var recording by remember { mutableStateOf(false) }
    var stopAsked by remember { mutableStateOf(false) }
    var levels by remember { mutableStateOf(emptyList<Pair<Float, Boolean>>()) } // of the bars, and whether they are green
    var time by remember { mutableLongStateOf(0L) }
    var heard by remember { mutableStateOf(false) }
    var take by remember { mutableStateOf<Take?>(null) }
    var player by remember { mutableStateOf<MediaPlayer?>(null) } // while the recording is played
    var tried by remember { mutableStateOf(false) }

    fun stopPlaying() {
        player?.release()
        player = null
    }

    fun discard() {
        stopPlaying()
        take?.file?.delete()
        take = null
    }
    DisposableEffect(recorder) {
        onDispose {
            recorder.cancel()
            discard()
        }
    }
    LaunchedEffect(correction) { discard() } // sent and corrected

    fun start() {
        onError(null)
        try {
            recorder.start()
            levels = emptyList()
            time = 0
            heard = false
            stopAsked = false
            recording = true
        } catch (e: ApiException) {
            onError(e.userMessage)
        }
    }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) start() else onError("Accès au micro refusé")
    }
    LaunchedEffect(recording) {
        if (!recording) return@LaunchedEffect
        val started = SystemClock.elapsedRealtime()
        val detector = VoiceDetector()
        recorder.level() // the first measure is always 0
        do {
            delay(TICK_MS)
            val now = SystemClock.elapsedRealtime()
            detector.add(recorder.level(), now)
            levels = detector.levels.zip(detector.voiced).takeLast(BARS)
            time = now - started
            heard = detector.heard
        } while (!stopAsked && detector.silentFor(now) < SILENCE_MS && time < MAX_RECORDING_MS)
        // Only changed here: it restarts this effect, which must first keep the recording.
        recording = false
        tried = true
        val file = recorder.stop()
        if (file == null) {
            onError("Enregistrement trop court")
        } else {
            take = Take(file, summary(detector.levels), time, detector.heard)
        }
    }
    LaunchedEffect(player) {
        val current = player ?: return@LaunchedEffect
        while (player === current) { // released otherwise
            time = current.currentPosition.toLong()
            delay(TICK_MS)
        }
    }

    fun play(recorded: Take) {
        if (player != null) return stopPlaying()
        val created = MediaPlayer()
        try {
            created.setDataSource(recorded.file.path)
            created.setOnCompletionListener { stopPlaying() }
            created.prepare()
            created.start()
            time = 0
            player = created
        } catch (_: Exception) {
            created.release()
            onError("Lecture impossible")
        }
    }

    Text(exercise.sentence.orEmpty(), color = Palette.text, fontSize = 24.sp, lineHeight = 36.sp)
    if (over) return
    val current = take
    if (recording || current != null) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            val shownTime = if (current != null && player == null) current.duration else time
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                val bars = when {
                    current == null -> levels
                    player == null -> current.levels.map { it to true }
                    else -> current.levels.mapIndexed { i, level -> level to (i * current.duration <= time * BARS) }
                }
                Levels(bars, Modifier.weight(1f))
                Text(String.format(Locale.FRANCE, "%.1f s", shownTime / 1000f), color = Palette.muted, fontSize = 14.sp)
            }
            Text(
                when {
                    current?.heard == true -> "Voix enregistrée"
                    current != null -> "Aucune voix détectée : réécoutez avant d'envoyer"
                    heard -> "Voix captée"
                    else -> "Parlez, l'enregistrement s'arrête après 1,3 s de silence"
                },
                color = Palette.muted,
                fontSize = 14.sp,
            )
        }
    }
    if (current != null) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(if (player != null) "Arrêter la lecture" else "Réécouter", { play(current) }, Modifier.fillMaxWidth(), ghost = true, enabled = !busy)
            Button("Supprimer l'enregistrement", ::discard, Modifier.fillMaxWidth(), ghost = true, enabled = !busy)
            Button(
                if (busy) "Analyse…" else "Envoyer",
                {
                    stopPlaying()
                    onSend(current.file)
                },
                Modifier.fillMaxWidth(),
                enabled = !busy,
            )
        }
        return
    }
    Button(
        when {
            recording -> "Arrêter"
            tried -> "Recommencer"
            else -> "Enregistrer"
        },
        {
            when {
                recording -> stopAsked = true
                ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED -> start()
                else -> permission.launch(Manifest.permission.RECORD_AUDIO)
            }
        },
        Modifier.fillMaxWidth(),
        ghost = true,
        enabled = recording || !busy,
    )
}

/** The whole recording in the bars: loudest level of each part. */
private fun summary(levels: List<Float>): List<Float> {
    val size = maxOf(1f, levels.size / BARS.toFloat())
    return List(BARS) { i ->
        val from = (i * size).toInt().coerceAtMost(levels.size)
        val to = ceil((i + 1) * size).toInt().coerceIn(from, levels.size)
        levels.subList(from, to).maxOrNull() ?: 0f
    }
}

/** Levels as vertical bars; the ones not measured yet are the lowest. */
@Composable
private fun Levels(levels: List<Pair<Float, Boolean>>, modifier: Modifier) {
    Canvas(modifier.height(48.dp)) {
        val gap = 2.dp.toPx()
        val width = (size.width - gap * (BARS - 1)) / BARS
        repeat(BARS) { i ->
            val (level, green) = levels.getOrNull(i) ?: (0f to false)
            val height = size.height * (sqrt(level) * 1.1f).coerceIn(0.06f, 1f)
            drawRoundRect(
                if (green) Palette.accent else Palette.slot,
                Offset(i * (width + gap), (size.height - height) / 2),
                Size(width, height),
                CornerRadius(width / 2),
            )
        }
    }
}

/** Words to put back in order: a tapped one goes to the first free place, a placed one goes back
 *  to the others. The words given as hints do not move. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Writing(exercise: Exercise, correction: Correction?, busy: Boolean, onAnswer: (List<String>) -> Unit) {
    // For each place, index of the word put there (in `exercise.words`).
    var filled by remember { mutableStateOf(List<Int?>(exercise.places.size) { null }) }
    // Words of the last answer, right or wrong, until they are moved.
    var marks by remember { mutableStateOf(emptyMap<Int, Boolean>()) }
    LaunchedEffect(correction) {
        marks = filled.withIndex().mapNotNull { (place, word) -> word?.let { it to (correction?.placed?.getOrNull(place) ?: return@let null) } }.toMap()
    }
    // The word in the first place takes a capital, whichever it is.
    fun shown(place: Int, word: String) = if (place == 0) word.replaceFirstChar { it.uppercase() } else word
    val bank = exercise.words.indices - filled.filterNotNull().toSet()
    var bankHeight by remember { mutableIntStateOf(0) } // the button does not move

    fun move(word: Int) {
        if (busy) return
        val from = filled.indexOf(word)
        val to = if (from >= 0) from else exercise.places.indices.first { exercise.places[it] == null && filled[it] == null }
        filled = filled.toMutableList().also { it[to] = if (from >= 0) null else word }
        marks = marks - word
    }

    Column(verticalArrangement = Arrangement.spacedBy(24.dp)) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            exercise.places.forEachIndexed { place, given ->
                val word = filled[place]
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    if (place == 0) Punctuation(exercise.opening)
                    Box(
                        Modifier
                            .height(TILE_HEIGHT)
                            .widthIn(min = if (given == null && word == null) 64.dp else 0.dp)
                            .drawBehind {
                                val line = 1.dp.toPx()
                                if (given == null) drawRect(Palette.slot, Offset(0f, size.height - line), Size(size.width, line))
                            },
                        contentAlignment = Alignment.Center,
                        propagateMinConstraints = true,
                    ) {
                        when {
                            given != null -> Text(
                                shown(place, given),
                                color = Palette.text,
                                fontSize = 18.sp,
                                textAlign = TextAlign.Center,
                                modifier = Modifier.wrapContentHeight().padding(horizontal = 4.dp),
                            )
                            word != null -> Tile(shown(place, exercise.words[word]), marks[word]) { move(word) }
                        }
                    }
                    if (place == exercise.places.lastIndex) Punctuation(exercise.closing)
                }
            }
        }
        FlowRow(
            Modifier.heightIn(min = with(LocalDensity.current) { bankHeight.toDp() }).onSizeChanged { bankHeight = maxOf(bankHeight, it.height) },
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            bank.forEach { word -> Tile(exercise.words[word], null) { move(word) } }
        }
    }
    Button(
        "Vérifier",
        { onAnswer(exercise.places.mapIndexed { place, given -> given ?: exercise.words[filled[place]!!] }) },
        Modifier.fillMaxWidth(),
        enabled = bank.isEmpty() && !busy,
    )
}

private val TILE_HEIGHT = 44.dp

/** Around the sentence, given. */
@Composable
private fun Punctuation(text: String) {
    if (text.isNotEmpty()) Text(text, color = Palette.text, fontSize = 18.sp)
}

/** Word that can be moved; `right` null = not corrected. */
@Composable
private fun Tile(text: String, right: Boolean?, onClick: () -> Unit) {
    Box(
        Modifier
            .height(TILE_HEIGHT)
            .clip(Shape8)
            .background(Palette.surface)
            .border(1.dp, Palette.line, Shape8)
            .clickable(role = Role.Button, onClick = onClick)
            .padding(horizontal = 12.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text,
            color = when (right) {
                null -> Palette.text
                true -> Palette.accent
                false -> Palette.red
            },
            fontSize = 18.sp,
        )
    }
}
