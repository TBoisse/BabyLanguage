// Words of the active profile, its training settings, the other languages (switching stays on this
// tab) and the account.

package com.babylanguage.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.ApiException
import com.babylanguage.app.data.Part
import com.babylanguage.app.data.Profile
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Status
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.ConfirmDialog
import com.babylanguage.app.ui.components.Confirmation
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Input
import com.babylanguage.app.ui.components.Label
import com.babylanguage.app.ui.components.LanguagePair
import com.babylanguage.app.ui.components.Logo
import com.babylanguage.app.ui.components.Select
import com.babylanguage.app.ui.components.StateCount
import com.babylanguage.app.ui.components.Switch
import kotlinx.coroutines.flow.filter
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** States of the words, in the order of the breakdown. */
private val STATES = listOf(
    Triple(Status.KNOWN, Palette.accent, "appris"),
    Triple(Status.LEARNING, Palette.yellow, "en cours"),
    Triple(Status.TO_LEARN, Palette.orange, "à apprendre"),
    Triple(Status.SEEN, Palette.strongRed, "vus"),
)

@Composable
private fun ProfilePair(session: Session, p: Profile, modifier: Modifier) =
    LanguagePair(session.languageName(p.sourceLang), session.languageName(p.targetLang), modifier)

@Composable
fun ProfileScreen(session: Session) {
    val scope = rememberCoroutineScope()
    val profile = session.profile
    var counts by remember { mutableStateOf<Map<Int, Map<String, Int>>>(emptyMap()) } // by profile, then status
    var asked by remember { mutableStateOf<Confirmation?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(session.profiles.map { it.id }) {
        try {
            counts = Api.get<Map<Int, Map<String, Int>>>("/profiles/counts")
        } catch (e: ApiException) {
            error = e.userMessage
        }
    }

    fun attempt(action: suspend () -> Unit) {
        error = null
        scope.launch {
            try {
                action()
            } catch (e: ApiException) {
                error = e.userMessage
            }
        }
    }

    ConfirmDialog(asked) { asked = null }
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 24.dp),
        verticalArrangement = Arrangement.spacedBy(32.dp),
    ) {
        Column {
            Logo()
            ErrorText(error)
            if (profile != null) {
                Words(session, profile, counts[profile.id].orEmpty()) {
                    val pair = "${session.languageName(profile.sourceLang)} → ${session.languageName(profile.targetLang)}"
                    asked = Confirmation(
                        "Supprimer la session $pair ?",
                        "Ses extractions et toute sa progression seront perdues.",
                        "Supprimer la session",
                        "Garder la session",
                    ) {
                        attempt {
                            Api.call("/profiles/${profile.id}", "DELETE")
                            session.refresh()
                        }
                    }
                }
                key(profile.id) { Settings(session, profile) }
            }
        }
        Languages(session, counts)
        AccountActions(
            session,
            onSignOut = {
                asked = Confirmation("Se déconnecter ?", null, "Me déconnecter", "Rester connecté", danger = false) { session.signOut() }
            },
            onDelete = {
                asked = Confirmation(
                    "Supprimer le compte ?",
                    "Toutes vos sessions, vos extractions et votre progression seront définitivement supprimées.",
                    "Supprimer mon compte",
                    "Garder mon compte",
                ) { attempt { session.deleteAccount() } }
            },
        )
    }
}

@Composable
private fun TextAction(label: String, color: Color, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Text(label, color = color, fontSize = 14.sp, modifier = modifier.clickable(role = Role.Button, onClick = onClick).padding(vertical = 12.dp))
}

/** Words learned and their breakdown. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Words(session: Session, profile: Profile, counts: Map<String, Int>, onDelete: () -> Unit) {
    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Row(Modifier.alignByBaseline(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Session en cours :", color = Palette.muted)
            ProfilePair(session, profile, Modifier)
        }
        TextAction("Supprimer la session", Palette.faint, Modifier.alignByBaseline(), onDelete)
    }
    val known = counts[Status.KNOWN] ?: 0
    Row {
        Text(
            "$known",
            color = Palette.accent,
            fontSize = 60.sp,
            lineHeight = 60.sp,
            letterSpacing = (-3).sp,
            fontWeight = FontWeight.ExtraBold,
            modifier = Modifier.alignByBaseline(),
        )
        Text(" mot${if (known > 1) "s" else ""} appris", color = Palette.text, modifier = Modifier.padding(start = 4.dp).alignByBaseline())
    }
    Row(Modifier.padding(top = 16.dp).fillMaxWidth().height(12.dp).background(Palette.line)) {
        STATES.forEach { (status, color, _) ->
            val n = counts[status] ?: 0
            if (n > 0) Box(Modifier.weight(n.toFloat()).fillMaxHeight().background(color))
        }
    }
    FlowRow(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        STATES.forEach { (status, color, name) -> StateCount(color, "${counts[status] ?: 0} $name") }
    }
}

/** Parts of the training and words per day; keyed by profile, so that it follows the active one. */
@Composable
private fun Settings(session: Session, profile: Profile) {
    val scope = rememberCoroutineScope()
    var dailyKnown by rememberSaveable { mutableStateOf(profile.dailyKnown.toString()) }
    var dailyLearning by rememberSaveable { mutableStateOf(profile.dailyLearning.toString()) }
    var parts by rememberSaveable { mutableStateOf(Part.entries.filter(profile::trains).map { it.key }) }
    var message by remember { mutableStateOf<String?>(null) }

    Column(Modifier.padding(top = 32.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Part.entries.chunked(2).forEach { row ->
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                row.forEach { part ->
                    val on = part.key in parts
                    Column(
                        Modifier
                            .weight(1f)
                            .heightIn(min = 96.dp)
                            .border(1.dp, if (on) Palette.accent else Palette.line)
                            .toggleable(on, role = Role.Switch) { parts = if (it) parts + part.key else parts - part.key }
                            .padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(24.dp),
                    ) {
                        Text(part.label, color = if (on) Palette.text else Palette.muted, fontSize = 14.sp)
                        Switch(on, width = 44.dp, height = 24.dp, margin = 4.dp)
                    }
                }
                if (row.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
    Row(Modifier.padding(top = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        NumberField("Révisions par jour", dailyKnown, Modifier.weight(1f)) { dailyKnown = it }
        NumberField("Nouveaux mots par jour", dailyLearning, Modifier.weight(1f)) { dailyLearning = it }
    }
    Button(
        "Enregistrer",
        {
            scope.launch {
                message = try {
                    val body = buildJsonObject {
                        put("daily_known", dailyKnown.toIntOrNull() ?: 0)
                        put("daily_learning", dailyLearning.toIntOrNull() ?: 0)
                        Part.entries.forEach { put("train_${it.key}", it.key in parts) }
                    }
                    Api.call("/profiles/${profile.id}", "PATCH", body)
                    session.refresh()
                    "Enregistré."
                } catch (e: ApiException) {
                    e.userMessage
                }
            }
        },
        Modifier.fillMaxWidth().padding(top = 16.dp),
    )
    message?.let { Text(it, color = Palette.muted, fontSize = 14.sp, modifier = Modifier.padding(top = 8.dp)) }
}

@Composable
private fun NumberField(label: String, value: String, modifier: Modifier, onChange: (String) -> Unit) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Label(label)
        Input(value, { onChange(it.filter(Char::isDigit).take(4)) }, "", keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
    }
}

/** The other profiles, then a new one. */
@Composable
private fun Languages(session: Session, counts: Map<Int, Map<String, Int>>) {
    val scope = rememberCoroutineScope()
    val none = session.profiles.isEmpty()
    var adding by rememberSaveable(none) { mutableStateOf(none) } // open again once the last one is deleted
    var source by rememberSaveable { mutableStateOf("fr") }
    var target by rememberSaveable { mutableStateOf("fr") }
    var error by remember { mutableStateOf<String?>(null) }

    fun create() {
        error = null
        scope.launch {
            try {
                val body = buildJsonObject {
                    put("source_lang", source)
                    put("target_lang", target)
                }
                val created = Api.send<Profile>("/profiles", body = body)
                session.refresh()
                session.selectProfile(created.id)
                adding = false
            } catch (e: ApiException) {
                error = e.userMessage
            }
        }
    }

    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        session.profiles.filter { it.id != session.profile?.id }.forEach { p ->
            Row(
                Modifier.fillMaxWidth().clickable { session.selectProfile(p.id) }.heightIn(min = 44.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                ProfilePair(session, p, Modifier.weight(1f))
                Text("${counts[p.id]?.get(Status.KNOWN) ?: 0} appris", color = Palette.muted, fontSize = 14.sp)
            }
        }
        Text(
            "Ajouter une session",
            color = Palette.accent,
            modifier = Modifier.fillMaxWidth().clickable(role = Role.Button) { adding = !adding }.padding(vertical = 10.dp),
        )
        if (adding) {
            val codes = session.languages.keys.toList()
            Column(Modifier.padding(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Label("J'apprends")
                    Select(codes, source, session::languageName) { source = it }
                }
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Label("Langue de référence")
                    Select(codes, target, session::languageName) { target = it }
                }
                if (error != null) Text(error.orEmpty(), color = Palette.red, fontSize = 14.sp)
                Button("Ajouter", { create() }, Modifier.fillMaxWidth())
            }
        }
    }
}

@Composable
private fun AccountActions(session: Session, onSignOut: () -> Unit, onDelete: () -> Unit) {
    Column {
        Text(session.account?.displayName.orEmpty(), color = Palette.text, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(session.account?.email.orEmpty(), color = Palette.faint, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Row(Modifier.padding(top = 4.dp)) {
            TextAction("Déconnexion", Palette.muted, onClick = onSignOut)
            Spacer(Modifier.weight(1f))
            TextAction("Supprimer le compte", Palette.red, onClick = onDelete)
        }
    }
}
