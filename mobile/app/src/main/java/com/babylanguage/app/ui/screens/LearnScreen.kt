// Today's training and its month or, before a program, the choice of a level and texts.

package com.babylanguage.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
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
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.Tab
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.ApiException
import com.babylanguage.app.data.Level
import com.babylanguage.app.data.Part
import com.babylanguage.app.data.Profile
import com.babylanguage.app.data.Program
import com.babylanguage.app.data.ProgramTexts
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Step
import com.babylanguage.app.data.Training
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.openPart
import com.babylanguage.app.openTab
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.AppIcon
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.Check
import com.babylanguage.app.ui.components.ConfirmDialog
import com.babylanguage.app.ui.components.Confirmation
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.LibraryFilters
import com.babylanguage.app.ui.components.LineIcon
import com.babylanguage.app.ui.components.Logo
import com.babylanguage.app.ui.components.PageLoading
import com.babylanguage.app.ui.components.PageTitle
import com.babylanguage.app.ui.components.Pager
import com.babylanguage.app.ui.components.SEARCH_DELAY
import com.babylanguage.app.ui.components.Shape12
import com.babylanguage.app.ui.components.Shape8
import com.babylanguage.app.ui.components.libraryParams
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

private const val DAYS = 30 // length of a program, before it starts
private val VERBS = mapOf(
    Part.Vocabulary to "Retenir",
    Part.Reading to "Lire",
    Part.Listening to "Écouter",
    Part.Speaking to "Parler",
    Part.Writing to "Écrire",
)

@Composable
fun LearnScreen(session: Session, nav: NavHostController) {
    val profile = session.profile ?: return
    val scope = rememberCoroutineScope()
    val path = "/profiles/${profile.id}/program"
    var training by remember(profile.id) { mutableStateOf<Training?>(null) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    fun run(action: suspend () -> Training) {
        if (busy) return
        busy = true
        error = null
        scope.launch {
            try {
                training = action()
            } catch (e: ApiException) {
                error = e.userMessage
            } finally {
                busy = false
            }
        }
    }
    suspend fun load() = Api.get<Training>("$path?texts=false") // the texts come page by page
    LaunchedEffect(profile.id) {
        try {
            training = load()
        } catch (e: ApiException) {
            error = e.userMessage
        }
    }

    val current = training ?: return PageLoading(error)
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
        Logo()
        when {
            current.choosing -> {
                Intro(session, profile, current)
                ChooseProgram(profile.id, current, busy, error, onAnalyse = { nav.openTab(Tab.Extract) }) { level, texts ->
                    run {
                        Api.send<Training>(path, body = buildJsonObject {
                            put("level", level.level)
                            putJsonArray("extraction_ids") { texts.forEach { add(it) } }
                        })
                    }
                }
            }
            current.steps.isNotEmpty() -> {
                Intro(session, profile, current)
                TodayParts(current.steps, gauges = current.learnParts == "gauges", nav)
                current.program?.let { program ->
                    Month(program, current.steps) {
                        run {
                            Api.call(path, "DELETE")
                            load()
                        }
                    }
                }
                ErrorText(error)
            }
            else -> {
                Text("Toutes les parties de l'entraînement sont désactivées.", color = Palette.muted)
                Text("Les activer", color = Palette.accent, modifier = Modifier.clickable { nav.openTab(Tab.Profile) }.padding(vertical = 12.dp))
            }
        }
    }
}

/** "d'espagnol", "de japonais". */
private fun ofLanguage(name: String): String = name.lowercase().let { if (it.first() in "aei") "d'$it" else "de $it" }

/** Title, then one verb per part switched on, green once that part is finished today. */
@Composable
private fun Intro(session: Session, profile: Profile, training: Training) {
    val language = ofLanguage(session.languageName(profile.sourceLang))
    if (!training.choosing && training.program == null) { // only vocabulary is switched on
        PageTitle("Un peu $language chaque jour")
        Text("Vos révisions du jour et quelques mots nouveaux.", color = Palette.muted, fontSize = 14.sp, modifier = Modifier.padding(top = 16.dp))
        return
    }
    Text(
        buildAnnotatedString {
            withStyle(SpanStyle(fontSize = 48.sp, letterSpacing = (-2.4).sp)) { append("${training.program?.duration ?: DAYS} jours") }
            withStyle(SpanStyle(color = Palette.faint, fontSize = 20.sp)) { append(" $language") }
        },
        color = Palette.text,
        lineHeight = 48.sp,
        fontWeight = FontWeight.ExtraBold,
    )
    Text(
        buildAnnotatedString {
            VERBS.filterKeys(profile::trains).forEach { (part, verb) ->
                val finished = training.steps.any { it.key == part.key && it.finished }
                withStyle(SpanStyle(color = if (finished) Palette.accent else Palette.muted)) { append("$verb. ") }
            }
            append("Un mois $language, avec vos propres textes.")
        },
        color = Palette.muted,
        fontSize = 14.sp,
        modifier = Modifier.padding(top = 16.dp),
    )
}

@Composable
private fun SectionTitle(text: String, modifier: Modifier = Modifier) {
    Text(text, color = Palette.text, fontWeight = FontWeight.SemiBold, modifier = modifier.semantics { heading() })
}

/** "2 phrases à écouter": what is left to do in a part. */
private fun remaining(step: Step): String {
    val s = if (step.left > 1) "s" else ""
    return "${step.left} " + when (Part.of(step.key)) {
        Part.Vocabulary -> "mot$s"
        Part.Reading -> "passage$s à lire"
        Part.Listening -> "phrase$s à écouter"
        Part.Speaking -> "phrase$s à dire"
        Part.Writing -> "phrase$s à reconstituer"
        null -> ""
    }
}

/** Two ways of showing the parts, for the A/B test. Nothing to open once a part is finished. */
@Composable
private fun TodayParts(steps: List<Step>, gauges: Boolean, nav: NavHostController) {
    SectionTitle("Aujourd'hui", Modifier.padding(top = 32.dp, bottom = if (gauges) 16.dp else 8.dp))
    if (gauges) PartGauges(steps, nav) else PartButtons(steps, nav)
    if (steps.any { it.total > 0 } && steps.none { it.left > 0 }) {
        Text("Entraînement du jour terminé.", color = Palette.accent, fontSize = 14.sp, modifier = Modifier.padding(top = 24.dp))
    }
}

/** Buttons that fill up with the progress of the day. */
@Composable
private fun PartGauges(steps: List<Step>, nav: NavHostController) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        steps.forEach { step ->
            val todo = step.left > 0
            val color = if (todo) Palette.text else if (step.finished) Palette.accent else Palette.faint
            Row(
                Modifier
                    .fillMaxWidth()
                    .clip(Shape8)
                    .background(if (todo) Palette.line else Color.Transparent)
                    .drawBehind {
                        val done = step.done.toFloat() / maxOf(1, step.total)
                        drawRect(Palette.accent.copy(alpha = if (todo) 0.35f else 0.15f), size = Size(size.width * done, size.height))
                    }
                    .then(if (todo) Modifier.clickable(role = Role.Button) { nav.openPart(step.key) } else Modifier)
                    .heightIn(min = 56.dp)
                    .padding(horizontal = 16.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Box(Modifier.size(20.dp)) {
                    if (todo) LineIcon(AppIcon.Play, color, 20.dp) else if (step.finished) LineIcon(AppIcon.Check, color, 20.dp)
                }
                Text(Part.of(step.key)?.label ?: step.key, color = color, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                Text(if (step.total > 0) "${step.done} / ${step.total}" else "Rien aujourd'hui", color = color, fontSize = 14.sp)
            }
        }
    }
}

/** Ruled lines, each with its own button; the whole line can be tapped. */
@Composable
private fun PartButtons(steps: List<Step>, nav: NavHostController) {
    HorizontalDivider(color = Palette.line)
    steps.forEach { step ->
        Row(
            Modifier
                .fillMaxWidth()
                .then(if (step.left > 0) Modifier.clickable(role = Role.Button) { nav.openPart(step.key) } else Modifier)
                .heightIn(min = 72.dp)
                .padding(vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Column(Modifier.weight(1f)) {
                Text(Part.of(step.key)?.label ?: step.key, color = Palette.text, fontWeight = FontWeight.Medium)
                Text(
                    when {
                        step.left > 0 -> remaining(step)
                        step.finished -> "${step.done} / ${step.total}"
                        else -> "Rien aujourd'hui"
                    },
                    color = Palette.muted,
                    fontSize = 14.sp,
                )
            }
            if (step.left > 0) {
                Text(
                    if (step.done > 0) "Continuer" else "Commencer",
                    color = Palette.accent,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.Medium,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.widthIn(min = 128.dp).border(1.dp, Palette.accent, Shape8).padding(horizontal = 16.dp, vertical = 8.dp),
                )
            } else if (step.finished) {
                Row(
                    Modifier.widthIn(min = 128.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
                ) {
                    LineIcon(AppIcon.Check, Palette.accent, 16.dp)
                    Text("Terminé", color = Palette.accent, fontSize = 14.sp)
                }
            }
        }
        HorizontalDivider(color = Palette.line)
    }
}

/** Progress of the whole program. */
@Composable
private fun Month(program: Program, steps: List<Step>, onStop: () -> Unit) {
    var asked by remember { mutableStateOf<Confirmation?>(null) }
    ConfirmDialog(asked) { asked = null }
    Column(Modifier.padding(top = 32.dp)) {
        val day = if (program.day <= program.duration) "Jour ${program.day} sur ${program.duration}" else "Programme de ${program.duration} jours écoulé"
        SectionTitle("$day · ${program.levelName}", Modifier.padding(bottom = 16.dp))
        Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
            steps.forEach { step ->
                val overall = step.overall ?: return@forEach
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row {
                        Text(Part.of(step.key)?.label ?: step.key, color = Palette.muted, fontSize = 14.sp, modifier = Modifier.weight(1f))
                        Text("${overall.done} / ${overall.total}", color = Palette.text, fontSize = 14.sp)
                    }
                    Box(Modifier.fillMaxWidth().height(4.dp).background(Palette.line)) {
                        Box(Modifier.fillMaxWidth(overall.done.toFloat() / maxOf(1, overall.total)).fillMaxHeight().background(Palette.accent))
                    }
                }
            }
        }
        Text(
            "Arrêter le programme",
            color = Palette.faint,
            fontSize = 14.sp,
            modifier = Modifier
                .padding(top = 20.dp)
                .clickable(role = Role.Button) {
                    asked = Confirmation(
                        "Arrêter le programme ?",
                        "Sa progression sera perdue.",
                        "Arrêter le programme",
                        "Continuer le programme",
                        onConfirm = onStop,
                    )
                }
                .padding(vertical = 12.dp),
        )
    }
}

@Composable
private fun ChooseProgram(
    profileId: Int,
    training: Training,
    busy: Boolean,
    error: String?,
    onAnalyse: () -> Unit,
    onStart: (Level, List<Int>) -> Unit,
) {
    var levelKey by rememberSaveable { mutableStateOf(training.levels.first().level) }
    var chosen by rememberSaveable(profileId) { mutableStateOf(emptyList<Int>()) } // kept from one page to another
    val level = training.levels.first { it.level == levelKey }

    SectionTitle("Niveau", Modifier.padding(top = 32.dp, bottom = 16.dp))
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        training.levels.forEach { item ->
            LevelCard(item, item.level == levelKey, enabled = training.usable >= item.texts) { levelKey = item.level }
        }
    }
    if (training.usable < training.levels.minOf { it.texts }) {
        val s = if (training.usable > 1) "s" else ""
        Text("${training.usable} texte$s analysé$s pour l'instant.", color = Palette.muted, fontSize = 14.sp, modifier = Modifier.padding(top = 32.dp, bottom = 16.dp))
        Button("Analyser un texte", onAnalyse)
        return
    }
    SectionTitle("Choisissez ${level.texts} textes", Modifier.padding(top = 32.dp, bottom = 16.dp))
    ProgramTextList(profileId, chosen, full = chosen.size >= level.texts) { id -> chosen = if (id in chosen) chosen - id else chosen + id }
    ErrorText(error)
    val ready = chosen.size == level.texts
    Button(
        if (ready) "Commencer le programme" else "${chosen.size} / ${level.texts} textes",
        { onStart(level, chosen) },
        Modifier.fillMaxWidth().padding(top = 16.dp),
        enabled = ready && !busy,
    )
}

@Composable
private fun LevelCard(level: Level, selected: Boolean, enabled: Boolean, onSelect: () -> Unit) {
    Column(
        Modifier
            .fillMaxWidth()
            .alpha(if (enabled) 1f else 0.5f)
            .clip(Shape12)
            .background(if (selected) Palette.surface else Color.Transparent)
            .border(1.dp, if (selected) Palette.accent else Palette.line, Shape12)
            .selectable(selected, enabled, Role.RadioButton, onClick = onSelect)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row {
            Text(level.name, color = Palette.text, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f).alignByBaseline())
            Text("${level.texts} textes", color = Palette.muted, fontSize = 14.sp, modifier = Modifier.alignByBaseline())
        }
        val sections = level.perDay(Part.Reading)
        Text(
            "Par jour : $sections passage${if (sections > 1) "s" else ""} de ${level.readingWords} mots à lire, " +
                "${level.perDay(Part.Listening)} phrases à écouter, ${level.perDay(Part.Speaking)} à dire, " +
                "${level.perDay(Part.Writing)} à reconstituer",
            color = Palette.muted,
            fontSize = 14.sp,
        )
    }
}

/** Texts of the profile, with the filters and the pages of the library. `full`: no more can be chosen. */
@Composable
private fun ProgramTextList(profileId: Int, chosen: List<Int>, full: Boolean, onToggle: (Int) -> Unit) {
    var query by rememberSaveable { mutableStateOf("") }
    var source by rememberSaveable { mutableStateOf("") }
    var page by rememberSaveable { mutableIntStateOf(1) }
    var typing by remember { mutableStateOf(false) }
    var texts by remember(profileId) { mutableStateOf<ProgramTexts?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(profileId, source, query, page, typing) {
        if (typing) delay(SEARCH_DELAY)
        try {
            texts = Api.get<ProgramTexts>("/profiles/$profileId/program/texts?${libraryParams(query, source, page)}")
            error = null
        } catch (e: ApiException) {
            error = e.userMessage
        }
    }

    LibraryFilters(query, source, onDone = { typing = false }) { newQuery, newSource ->
        typing = newQuery != query
        query = newQuery
        source = newSource
        page = 1
    }
    ErrorText(error)
    val current = texts ?: return
    val filtered = query.isNotBlank() || source.isNotEmpty()
    // Same height on every page, so that the arrows do not move.
    Column(Modifier.heightIn(min = if (current.pages > 1 || filtered) 284.dp else 0.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        current.items.forEach { text ->
            val checked = text.id in chosen
            val enabled = checked || !full
            Row(
                Modifier
                    .fillMaxWidth()
                    .alpha(if (enabled) 1f else 0.5f)
                    .clip(Shape8)
                    .background(if (checked) Palette.surface else Color.Transparent)
                    .toggleable(checked, enabled, Role.Checkbox) { onToggle(text.id) }
                    .heightIn(min = 44.dp)
                    .padding(horizontal = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Check(checked)
                Text(text.title, color = Palette.text, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                Text("${text.sentences} phrase${if (text.sentences > 1) "s" else ""}", color = Palette.faint, fontSize = 14.sp)
            }
        }
        if (current.items.isEmpty()) Text("Aucun texte trouvé.", color = Palette.faint, fontSize = 14.sp, modifier = Modifier.padding(12.dp))
    }
    Pager(current.page, current.pages) {
        typing = false
        page = it
    }
}
