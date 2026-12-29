// Planning: account summary, profile summary and the 4-week review agenda.

package com.babylanguage.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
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
import com.babylanguage.app.data.Planning
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Status
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.openTab
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.Card
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Logo
import com.babylanguage.app.ui.components.NoProfile
import com.babylanguage.app.ui.components.PageLoading
import com.babylanguage.app.ui.components.Shape8
import kotlinx.coroutines.launch
import java.time.LocalDate

private val WEEKDAYS = listOf("lun", "mar", "mer", "jeu", "ven", "sam", "dim")
private val MONTHS = listOf("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PlanningScreen(session: Session, nav: NavHostController) {
    val profile = session.profile ?: return NoProfile { nav.openTab(Tab.Profile) }
    val scope = rememberCoroutineScope()
    var data by remember { mutableStateOf<Planning?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshing by remember { mutableStateOf(false) }

    suspend fun load() {
        try {
            data = Api.get<Planning>("/profiles/${profile.id}/planning?days=28")
            error = null
        } catch (e: Exception) {
            error = e.userMessage
        }
    }
    LaunchedEffect(profile.id) { load() }

    val planning = data ?: return PageLoading(error)
    val remaining = planning.training.sumOf { it.left }

    PullToRefreshBox(
        isRefreshing = refreshing,
        onRefresh = {
            scope.launch {
                refreshing = true
                load()
                refreshing = false
            }
        },
        modifier = Modifier.fillMaxSize(),
    ) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Logo()
            val account = session.account
            Card {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                    Box(Modifier.size(44.dp).background(Palette.accent.copy(alpha = 0.15f), CircleShape), contentAlignment = Alignment.Center) {
                        Text(account?.displayName?.take(1)?.uppercase().orEmpty(), color = Palette.accent, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
                    }
                    Column(Modifier.weight(1f)) {
                        Text(account?.displayName.orEmpty(), color = Palette.text, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        val s = planning.summary
                        Text(
                            "${s.profiles} profil${if (s.profiles > 1) "s" else ""} · ${s.known} appris · ${s.encountered} rencontrés",
                            color = Palette.muted,
                            fontSize = 14.sp,
                        )
                    }
                }
            }

            Card {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            buildAnnotatedString {
                                append(session.languageName(profile.sourceLang))
                                withStyle(SpanStyle(color = Palette.faint)) { append(" → ${session.languageName(profile.targetLang)}") }
                            },
                            color = Palette.text,
                            fontWeight = FontWeight.Medium,
                        )
                        Row(Modifier.padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                            Dot(Palette.strongRed, planning.counts[Status.SEEN] ?: 0)
                            Dot(Palette.orange, planning.counts[Status.TO_LEARN] ?: 0)
                            Dot(Palette.yellow, planning.counts[Status.LEARNING] ?: 0)
                            Dot(Palette.accent, planning.counts[Status.KNOWN] ?: 0)
                        }
                    }
                    if (remaining > 0) {
                        Button("$remaining à faire", { nav.openTab(Tab.Learn) })
                    } else if (planning.training.any { it.total > 0 }) {
                        Text("Terminé ✓", color = Palette.accent, fontSize = 14.sp)
                    }
                }
            }

            Agenda(planning)
            Text("Nombre de mots en cours à réviser par jour.", color = Palette.faint, fontSize = 12.sp)
            ErrorText(error)
        }
    }
}

@Composable
private fun Dot(color: Color, value: Int) {
    Text(
        buildAnnotatedString {
            withStyle(SpanStyle(color = color)) { append("● ") }
            append("$value")
        },
        color = Palette.muted,
        fontSize = 14.sp,
    )
}

/** Calendar grid starting on Monday; each day shows the number of due reviews. */
@Composable
private fun Agenda(planning: Planning) {
    if (planning.agenda.isEmpty()) return
    val first = LocalDate.parse(planning.agenda.first().day)
    val offset = first.dayOfWeek.value - 1
    val cells: List<Pair<Int, LocalDate>?> =
        List(offset) { null } + planning.agenda.mapIndexed { i, day -> i to LocalDate.parse(day.day) }

    Column(Modifier.padding(top = 12.dp)) {
        Row {
            WEEKDAYS.forEach {
                Text(it, color = Palette.faint, fontSize = 12.sp, textAlign = TextAlign.Center, modifier = Modifier.weight(1f).padding(bottom = 6.dp))
            }
        }
        cells.chunked(7).forEach { week ->
            Row {
                (0 until 7).forEach { column ->
                    Box(Modifier.weight(1f).aspectRatio(1f).padding(2.dp)) {
                        val cell = week.getOrNull(column) ?: return@Box
                        val (i, date) = cell
                        val due = planning.agenda[i].due
                        val today = i == 0
                        Column(
                            Modifier
                                .fillMaxSize()
                                .background(if (due > 0) Palette.surface else Color.Transparent, Shape8)
                                .border(1.dp, if (today) Palette.accent else Palette.line, Shape8),
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.Center,
                        ) {
                            val month = if (date.dayOfMonth == 1 || today) " ${MONTHS[date.monthValue - 1]}" else ""
                            Text("${date.dayOfMonth}$month", color = if (today) Palette.accent else Palette.faint, fontSize = 12.sp, lineHeight = 14.sp, maxLines = 1)
                            if (due > 0) {
                                Spacer(Modifier.size(2.dp))
                                Text("$due", color = Palette.text, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, lineHeight = 16.sp)
                            }
                        }
                    }
                }
            }
        }
    }
}
