// Account, profile switching (stays on this tab), new profile, daily settings, sign out.

package com.babylanguage.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.Part
import com.babylanguage.app.data.Profile
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.Card
import com.babylanguage.app.ui.components.Chip
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Input
import com.babylanguage.app.ui.components.Label
import com.babylanguage.app.ui.components.Shape8
import com.babylanguage.app.ui.components.Toggle
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ProfileScreen(session: Session) {
    val scope = rememberCoroutineScope()
    val profile = session.profile
    var source by rememberSaveable { mutableStateOf<String?>(null) }
    var target by rememberSaveable { mutableStateOf("fr") }
    var error by remember { mutableStateOf<String?>(null) }

    fun create() {
        val from = source ?: return
        error = null
        scope.launch {
            try {
                val body = buildJsonObject {
                    put("source_lang", from)
                    put("target_lang", target)
                }
                val created = Api.send<Profile>("/profiles", body = body)
                session.refresh()
                session.selectProfile(created.id)
                source = null
            } catch (e: Exception) {
                error = e.userMessage
            }
        }
    }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Card {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Column(Modifier.weight(1f)) {
                    Text(session.account?.displayName.orEmpty(), color = Palette.text)
                    Text(session.account?.email.orEmpty(), color = Palette.muted, fontSize = 13.sp)
                }
                Text("Déconnexion", color = Palette.muted, modifier = Modifier.clickable { session.signOut() })
            }
        }

        if (session.profiles.isNotEmpty()) {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                session.profiles.forEach { p ->
                    val active = p.id == profile?.id
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clip(Shape8)
                            .background(if (active) Palette.surface else Color.Transparent)
                            .clickable { session.selectProfile(p.id) }
                            .padding(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(pairLabel(session, p), color = Palette.text, modifier = Modifier.weight(1f))
                        if (active) Text("actif", color = Palette.accent, fontSize = 12.sp)
                    }
                }
            }
        }

        if (profile != null) key("settings:${profile.id}") { DailySettings(session, profile) }

        Card {
            Label("J'apprends")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                session.languages.keys.forEach { code ->
                    Chip(session.languageName(code), source == code) { source = code }
                }
            }
            Label("Traduit en")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                session.languages.keys.filter { it != source }.forEach { code ->
                    Chip(session.languageName(code), target == code) { target = code }
                }
            }
            Button("Ajouter", { create() }, Modifier.fillMaxWidth(), enabled = source != null && source != target)
        }
        ErrorText(error)

        if (profile != null) key("delete:${profile.id}") { DeleteProfile(session, profile) }
    }
}

private fun pairLabel(session: Session, p: Profile) = buildAnnotatedString {
    append(session.languageName(p.sourceLang))
    withStyle(SpanStyle(color = Palette.muted)) { append(" → ${session.languageName(p.targetLang)}") }
}

/** Daily n/m settings; keyed by profile so the form resets when switching profile. */
@Composable
private fun DailySettings(session: Session, profile: Profile) {
    val scope = rememberCoroutineScope()
    var dailyKnown by rememberSaveable { mutableStateOf(profile.dailyKnown.toString()) }
    var dailyLearning by rememberSaveable { mutableStateOf(profile.dailyLearning.toString()) }
    var parts by rememberSaveable { mutableStateOf(Part.entries.filter(profile::trains).map { it.key }) }
    var message by remember { mutableStateOf<String?>(null) }
    val number = KeyboardOptions(keyboardType = KeyboardType.Number)

    Card {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Label("Révisions / jour")
                Input(dailyKnown, { dailyKnown = it.filter(Char::isDigit) }, "", keyboardOptions = number)
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Label("Nouveaux mots / jour")
                Input(dailyLearning, { dailyLearning = it.filter(Char::isDigit) }, "", keyboardOptions = number)
            }
        }
        Column {
            Label("Entraînement")
            Part.entries.forEach { part ->
                Toggle(part.label, part.key in parts, Modifier.fillMaxWidth(), spread = true) { on ->
                    parts = if (on) parts + part.key else parts - part.key
                }
            }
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
                    } catch (e: Exception) {
                        e.userMessage
                    }
                }
            },
            Modifier.fillMaxWidth(),
            ghost = true,
        )
        message?.let { Text(it, color = Palette.muted, fontSize = 12.sp) }
    }
}

/** Two-step deletion (no confirm dialog); keyed by profile so it resets on switch. */
@Composable
private fun DeleteProfile(session: Session, profile: Profile) {
    val scope = rememberCoroutineScope()
    var confirm by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val label = "${session.languageName(profile.sourceLang)} → ${session.languageName(profile.targetLang)}"

    Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
        Text(
            if (confirm) "Confirmer : supprimer $label et sa progression" else "Supprimer ce profil",
            color = if (confirm) Palette.red else Palette.faint,
            textAlign = TextAlign.Center,
            modifier = Modifier.clickable {
                if (!confirm) {
                    confirm = true
                } else {
                    scope.launch {
                        try {
                            Api.call("/profiles/${profile.id}", "DELETE")
                            session.refresh()
                        } catch (e: Exception) {
                            error = e.userMessage
                        }
                    }
                }
            },
        )
        ErrorText(error)
    }
}
