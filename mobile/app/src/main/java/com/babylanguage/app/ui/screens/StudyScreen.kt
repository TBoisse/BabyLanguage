// Vocabulary part of the training: one card at a time, tap to reveal, then Encore / Difficile /
// Correct / Facile.

package com.babylanguage.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.Tab
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.Status
import com.babylanguage.app.data.Study
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.data.Session
import com.babylanguage.app.openNextPart
import com.babylanguage.app.openTab
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Logo
import com.babylanguage.app.ui.components.NoProfile
import com.babylanguage.app.ui.components.PageLoading
import com.babylanguage.app.ui.components.ProgressLine
import com.babylanguage.app.ui.components.Shape8
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

private val CARD_LABELS = mapOf(Status.TO_LEARN to "À APPRENDRE", Status.LEARNING to "EN COURS")

@Composable
fun StudyScreen(session: Session, nav: NavHostController) {
    val profile = session.profile ?: return NoProfile { nav.openTab(Tab.Profile) }
    val scope = rememberCoroutineScope()
    var study by remember { mutableStateOf<Study?>(null) }
    var revealed by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(profile.id) {
        revealed = false
        try {
            study = Api.get<Study>("/profiles/${profile.id}/study")
        } catch (e: Exception) {
            error = e.userMessage
        }
    }

    val current = study ?: return PageLoading(error)
    val card = current.card

    fun rate(rating: String) {
        if (card == null || busy) return
        busy = true
        scope.launch {
            try {
                study = Api.send<Study>("/profiles/${profile.id}/study/items/${card.itemId}", body = buildJsonObject { put("rating", rating) })
                revealed = false
                error = null
            } catch (e: Exception) {
                error = e.userMessage
                runCatching { study = Api.get<Study>("/profiles/${profile.id}/study") }
            } finally {
                busy = false
            }
        }
    }

    Column(Modifier.fillMaxSize()) {
        Logo()
        ProgressLine(current.done.toFloat() / maxOf(1, current.total))
        Text(
            if (current.total > 0) "${current.done} / ${current.total}" else "",
            color = Palette.faint,
            fontSize = 12.sp,
            textAlign = TextAlign.End,
            modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
        )
        ErrorText(error)

        if (card != null) {
            Column(
                Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .clickable(remember { MutableInteractionSource() }, indication = null) { revealed = true },
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterVertically),
            ) {
                CARD_LABELS[card.word.status]?.let { Text(it, color = Palette.faint, fontSize = 12.sp, letterSpacing = 0.3.sp) }
                Text(card.word.text, color = Palette.text, fontSize = 48.sp, lineHeight = 56.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center)
                card.word.reading?.let { Text(it, color = Palette.muted, fontSize = 18.sp) }
                Text(
                    card.word.translation ?: "—",
                    color = Palette.accent,
                    fontSize = 20.sp,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.padding(top = 24.dp).alpha(if (revealed) 1f else 0f),
                )
            }
            Box(Modifier.padding(bottom = 16.dp)) {
                if (revealed) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        RateButton("Encore", Palette.red, Palette.strongRed, !busy, Modifier.weight(1f)) { rate("again") }
                        RateButton("Difficile", Palette.softYellow, Palette.yellow, !busy, Modifier.weight(1f)) { rate("hard") }
                        RateButton("Correct", Palette.primary, null, !busy, Modifier.weight(1f)) { rate("good") }
                        RateButton("Facile", Palette.softSky, Palette.sky, !busy, Modifier.weight(1f)) { rate("easy") }
                    }
                } else {
                    Button("Afficher", { revealed = true }, Modifier.fillMaxWidth(), ghost = true)
                }
            }
        } else {
            Column(
                Modifier.weight(1f).fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
            ) {
                Text(if (current.total > 0) "Session du jour terminée." else "Rien à réviser aujourd'hui.", color = Palette.muted)
                Button("Continuer", { scope.launch { nav.openNextPart(profile.id) } }, ghost = true)
            }
        }
    }
}

/** `border` null = main button, filled. */
@Composable
private fun RateButton(label: String, color: Color, border: Color?, enabled: Boolean, modifier: Modifier, onClick: () -> Unit) {
    Box(
        modifier
            .clip(Shape8)
            .then(if (border == null) Modifier.background(Palette.accent) else Modifier.border(1.dp, border.copy(alpha = 0.4f), Shape8))
            .clickable(enabled = enabled, onClick = onClick)
            .padding(vertical = 12.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(label, color = color, fontWeight = FontWeight.Medium, fontSize = 15.sp, maxLines = 1)
    }
}
