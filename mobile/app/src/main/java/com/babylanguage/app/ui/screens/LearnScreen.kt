// Today's training: its parts and their progress or, before a program, the choice of a level and texts.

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
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.RadioButton
import androidx.compose.material3.RadioButtonDefaults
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
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.Tab
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.Level
import com.babylanguage.app.data.Part
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Step
import com.babylanguage.app.data.Training
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.openPart
import com.babylanguage.app.openTab
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Loading
import com.babylanguage.app.ui.components.NoProfile
import com.babylanguage.app.ui.components.ProgressLine
import com.babylanguage.app.ui.components.Shape8
import kotlinx.coroutines.launch
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

@Composable
fun LearnScreen(session: Session, nav: NavHostController) {
    val profile = session.profile ?: return NoProfile { nav.openTab(Tab.Profile) }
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
            } catch (e: Exception) {
                error = e.userMessage
            } finally {
                busy = false
            }
        }
    }
    LaunchedEffect(profile.id) {
        try {
            training = Api.get<Training>(path)
        } catch (e: Exception) {
            error = e.userMessage
        }
    }

    val current = training ?: return if (error != null) ErrorText(error) else Loading()
    if (current.choosing) {
        ChooseProgram(current, busy, error, onAnalyse = { nav.openTab(Tab.Extract) }) { level, texts ->
            run {
                Api.send<Training>(path, body = buildJsonObject {
                    put("level", level.level)
                    putJsonArray("extraction_ids") { texts.forEach { add(it) } }
                })
            }
        }
        return
    }
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        current.program?.let {
            val day = if (it.day <= it.duration) "Jour ${it.day} sur ${it.duration}" else "Programme de ${it.duration} jours écoulé"
            Text("$day · ${it.levelName}", color = Palette.muted, fontSize = 14.sp)
        }
        if (current.steps.isEmpty()) {
            Text("Toutes les parties de l'entraînement sont désactivées.", color = Palette.muted)
            Button("Les activer", { nav.openTab(Tab.Profile) }, Modifier.fillMaxWidth(), ghost = true)
        }
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            current.steps.forEach { step -> StepRow(step) { nav.openPart(step.key) } }
        }
        val next = current.steps.find { it.left > 0 }
        if (next != null) {
            Button("S'entraîner", { nav.openPart(next.key) }, Modifier.fillMaxWidth())
        } else if (current.steps.any { it.total > 0 }) {
            Text("Entraînement du jour terminé.", color = Palette.accent)
        }
        ErrorText(error)
        if (current.program != null) {
            StopProgram {
                run {
                    Api.call(path, "DELETE")
                    Api.get<Training>(path)
                }
            }
        }
    }
}

@Composable
private fun StepRow(step: Step, onClick: () -> Unit) {
    Column(
        Modifier.fillMaxWidth().clip(Shape8).clickable(onClick = onClick).padding(vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row {
            Text(Part.of(step.key)?.label ?: step.key, color = Palette.text, fontSize = 16.sp, modifier = Modifier.weight(1f))
            Text(
                if (step.total > 0) "${step.done} / ${step.total}" else "Rien aujourd'hui",
                color = if (step.left > 0) Palette.muted else Palette.accent,
                fontSize = 14.sp,
            )
        }
        step.overall?.let { ProgressLine(it.done.toFloat() / maxOf(1, it.total)) }
    }
}

/** Two-step (no dialog), like the other deletions. */
@Composable
private fun StopProgram(onStop: () -> Unit) {
    var confirm by remember { mutableStateOf(false) }
    Text(
        if (confirm) "Confirmer : la progression sera perdue" else "Arrêter le programme",
        color = if (confirm) Palette.red else Palette.faint,
        fontSize = 14.sp,
        modifier = Modifier.clickable { if (confirm) onStop() else confirm = true }.padding(vertical = 8.dp),
    )
}

@Composable
private fun ChooseProgram(
    training: Training,
    busy: Boolean,
    error: String?,
    onAnalyse: () -> Unit,
    onStart: (Level, List<Int>) -> Unit,
) {
    var levelKey by rememberSaveable { mutableStateOf(training.levels.first().level) }
    var chosen by rememberSaveable { mutableStateOf(emptyList<Int>()) }
    val level = training.levels.first { it.level == levelKey }
    val enough = training.texts.size >= training.levels.minOf { it.texts }
    val ready = chosen.size == level.texts

    Column(Modifier.fillMaxSize()) {
        LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(vertical = 16.dp)) {
            item { Text("Choisir le niveau du programme d'un mois.", color = Palette.text, modifier = Modifier.padding(bottom = 8.dp)) }
            items(training.levels, key = { it.level }) { item ->
                LevelRow(item, item.level == levelKey, enabled = training.texts.size >= item.texts) { levelKey = item.level }
            }
            if (enough) {
                item { Text("Choisir ${level.texts} textes.", color = Palette.text, modifier = Modifier.padding(top = 24.dp, bottom = 8.dp)) }
                items(training.texts, key = { it.id }) { text ->
                    val checked = text.id in chosen
                    val enabled = checked || chosen.size < level.texts
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .alpha(if (enabled) 1f else 0.5f)
                            .toggleable(checked, enabled, Role.Checkbox) { on -> chosen = if (on) chosen + text.id else chosen - text.id }
                            .padding(vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Checkbox(checked, null, colors = CheckboxDefaults.colors(checkedColor = Palette.accent, checkmarkColor = Palette.primary, uncheckedColor = Palette.faint))
                        Text(text.title, color = Palette.text, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                        Text("${text.sentences} phrase${if (text.sentences > 1) "s" else ""}", color = Palette.faint, fontSize = 12.sp)
                    }
                }
            } else {
                item {
                    val n = training.texts.size
                    val s = if (n > 1) "s" else ""
                    Text("$n texte$s analysé$s pour l'instant.", color = Palette.muted, modifier = Modifier.padding(top = 16.dp))
                }
            }
        }
        ErrorText(error)
        val button = Modifier.fillMaxWidth().padding(vertical = 12.dp)
        if (enough) {
            Button(if (ready) "Commencer" else "${chosen.size} / ${level.texts}", { onStart(level, chosen) }, button, enabled = ready && !busy)
        } else {
            Button("Analyser un texte", onAnalyse, button)
        }
    }
}

@Composable
private fun LevelRow(level: Level, selected: Boolean, enabled: Boolean, onSelect: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .alpha(if (enabled) 1f else 0.5f)
            .selectable(selected, enabled, Role.RadioButton, onClick = onSelect)
            .padding(vertical = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        RadioButton(selected, null, colors = RadioButtonDefaults.colors(selectedColor = Palette.accent, unselectedColor = Palette.faint))
        Column(Modifier.weight(1f)) {
            Text(level.name, color = Palette.text)
            val texts = level.perDay(Part.Reading)
            Text(
                "Par jour : $texts texte${if (texts > 1) "s" else ""} à lire, ${level.perDay(Part.Listening)} phrases à écouter, " +
                    "${level.perDay(Part.Speaking)} à dire, ${level.perDay(Part.Writing)} à compléter",
                color = Palette.muted,
                fontSize = 13.sp,
            )
        }
        Text("${level.texts} textes", color = Palette.muted, fontSize = 13.sp)
    }
}
