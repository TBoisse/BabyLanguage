// Planning: five weeks of training done (streaks) and of reviews to come, then today's training.

package com.babylanguage.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.Tab
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.ApiException
import com.babylanguage.app.data.Calendar
import com.babylanguage.app.data.CalendarDay
import com.babylanguage.app.data.Part
import com.babylanguage.app.data.Planning
import com.babylanguage.app.data.Profile
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Status
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.openPart
import com.babylanguage.app.openTab
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.AppIcon
import com.babylanguage.app.ui.components.Arrow
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.Card
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.LanguagePair
import com.babylanguage.app.ui.components.Logo
import com.babylanguage.app.ui.components.NoProfile
import com.babylanguage.app.ui.components.PageLoading
import com.babylanguage.app.ui.components.ProgressLine
import com.babylanguage.app.ui.components.Shape8
import com.babylanguage.app.ui.components.StateCount
import java.time.LocalDate
import kotlinx.coroutines.flow.filter
import kotlinx.coroutines.launch

private val WEEKDAYS = listOf("lun", "mar", "mer", "jeu", "ven", "sam", "dim")
private val MONTHS = listOf("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
private val TOTAL_WIDTH = 44.dp // days trained in the week

private fun shortDate(date: LocalDate) = "${date.dayOfMonth} ${MONTHS[date.monthValue - 1]}"

private fun daysInARow(n: Int) = "$n jour${if (n > 1) "s" else ""} d'affilée"

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PlanningScreen(session: Session, nav: NavHostController) {
    val profile = session.profile ?: return NoProfile { nav.openTab(Tab.Profile) }
    val scope = rememberCoroutineScope()
    val path = "/profiles/${profile.id}"
    var planning by remember(profile.id) { mutableStateOf<Planning?>(null) }
    var calendar by remember(profile.id) { mutableStateOf<Calendar?>(null) }
    var back by rememberSaveable(profile.id) { mutableIntStateOf(0) } // pages of weeks before today's
    var error by remember { mutableStateOf<String?>(null) }
    var refreshing by remember { mutableStateOf(false) }

    /** Returns whether the server answered. */
    suspend fun attempt(action: suspend () -> Unit) = try {
        action()
        error = null
    } catch (e: ApiException) {
        error = e.userMessage
    }

    suspend fun loadPlanning() = attempt { planning = Api.get<Planning>("$path/planning?days=1") }
    suspend fun loadCalendar() = attempt { calendar = Api.get<Calendar>("$path/calendar?back=$back") }
    LaunchedEffect(profile.id) { loadPlanning() }
    LaunchedEffect(profile.id, back) { loadCalendar() } // the weeks displayed stay until the others are there

    val today = planning
    val weeks = calendar
    if (today == null || weeks == null) return PageLoading(error)

    PullToRefreshBox(
        isRefreshing = refreshing,
        onRefresh = {
            scope.launch {
                refreshing = true
                loadPlanning()
                loadCalendar()
                refreshing = false
            }
        },
        modifier = Modifier.fillMaxSize(),
    ) {
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
            Logo()
            Weeks(weeks) { back = it }
            Agenda(weeks)
            ErrorText(error)
            Today(session, profile, today, nav)
        }
    }
}

/** Dates displayed, arrows to the other weeks and streak going on. */
@Composable
private fun Weeks(calendar: Calendar, onBack: (Int) -> Unit) {
    Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Arrow(AppIcon.Back, "Semaines précédentes", calendar.hasPrevious) { onBack(calendar.back + 1) }
            val (first, last) = LocalDate.parse(calendar.days.first().day) to LocalDate.parse(calendar.days.last().day)
            Text("${shortDate(first)} – ${shortDate(last)}", color = Palette.muted, fontSize = 14.sp)
            Arrow(AppIcon.Forward, "Semaines suivantes", calendar.back > 0) { onBack(calendar.back - 1) }
        }
        if (calendar.streak > 0) {
            Text(daysInARow(calendar.streak), color = Palette.accent, fontSize = 14.sp, modifier = Modifier.padding(bottom = 8.dp))
        }
    }
}

@Composable
private fun Agenda(calendar: Calendar) {
    Row {
        WEEKDAYS.forEach {
            Text(it, color = Palette.faint, fontSize = 12.sp, textAlign = TextAlign.Center, modifier = Modifier.weight(1f).padding(vertical = 8.dp))
        }
        Spacer(Modifier.width(TOTAL_WIDTH))
    }
    calendar.days.chunked(7).forEach { week ->
        HorizontalDivider(color = Palette.line)
        Row(Modifier.height(IntrinsicSize.Min).heightIn(min = 88.dp)) {
            week.forEach { Day(it, it.day == calendar.today, Modifier.weight(1f).fillMaxHeight()) }
            val trained = week.count { it.streak > 0 }
            Box(Modifier.width(TOTAL_WIDTH).fillMaxHeight(), contentAlignment = Alignment.CenterEnd) {
                if (trained > 0) Text("$trained / 7", color = if (trained == 7) Palette.accent else Palette.muted, fontSize = 14.sp, maxLines = 1)
            }
        }
    }
}

@Composable
private fun Day(day: CalendarDay, today: Boolean, modifier: Modifier) {
    val date = LocalDate.parse(day.day)
    Column(
        modifier.background(if (today) Palette.surface else Color.Transparent).padding(vertical = 8.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(
            if (date.dayOfMonth == 1) shortDate(date) else "${date.dayOfMonth}",
            color = if (today) Palette.accent else Palette.faint,
            fontSize = 12.sp,
            fontWeight = if (today) FontWeight.SemiBold else null,
            maxLines = 1,
            softWrap = false,
        )
        if (day.streak > 0) {
            StreakMark(day)
        } else if (day.due > 0) {
            Text("${day.due}", color = Palette.text, fontSize = 16.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 4.dp))
        }
    }
}

private val FLAME = PathParser().parsePathString("M12.5 0C13 5.5 22 9 22 18a10 10 0 0 1-20 0c0-5 3-7 3.5-11.5C7.3 7.5 8.5 9 9 11c2.5-3 3.8-6.5 3.5-11z").toPath()

/** Green disc, or flame when the whole day is done, with the length of the streak. */
@Composable
private fun StreakMark(day: CalendarDay) {
    val label = daysInARow(day.streak) + if (day.complete) ", entraînement complet" else ""
    val em = with(LocalDensity.current) { 14.sp.toDp() } // everything follows the size of the text
    val shape = if (day.complete) {
        Modifier.size(em * 2.3f, em * 2.7f).drawBehind {
            scale(size.width / 24f, size.height / 28f, Offset.Zero) { drawPath(FLAME, Palette.accent) }
        }
    } else {
        Modifier.size(em * 2.3f).background(Palette.accent, CircleShape)
    }
    Box(shape.clearAndSetSemantics { contentDescription = label }, contentAlignment = Alignment.Center) {
        Text(
            "${day.streak}",
            color = Palette.primary,
            fontSize = if (day.complete) 12.6.sp else 14.sp,
            lineHeight = 14.sp,
            fontWeight = FontWeight.Bold,
            maxLines = 1,
            softWrap = false,
            modifier = Modifier.padding(top = if (day.complete) em * 0.8f else 0.dp),
        )
    }
}

@Composable
private fun Today(session: Session, profile: Profile, planning: Planning, nav: NavHostController) {
    val steps = planning.training.filter { it.total > 0 }
    Card(Modifier.padding(top = 24.dp)) {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                LanguagePair(session.languageName(profile.sourceLang), session.languageName(profile.targetLang), Modifier.weight(1f).alignByBaseline(), FontWeight.Medium)
                if (steps.isNotEmpty()) Text("Aujourd'hui", color = Palette.accent, fontSize = 14.sp, modifier = Modifier.alignByBaseline())
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                listOf(
                    Status.SEEN to Palette.strongRed,
                    Status.TO_LEARN to Palette.orange,
                    Status.LEARNING to Palette.yellow,
                    Status.KNOWN to Palette.accent,
                ).forEach { (status, color) -> StateCount(color, "${planning.counts[status] ?: 0}") }
            }
        }
        Column(Modifier.padding(vertical = if (steps.isEmpty()) 4.dp else 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            steps.forEach { step ->
                Column(Modifier.fillMaxWidth().clip(Shape8).clickable { nav.openPart(step.key) }.padding(vertical = 4.dp)) {
                    Row {
                        Text(Part.of(step.key)?.label ?: step.key, color = if (step.finished) Palette.accent else Palette.text, modifier = Modifier.weight(1f))
                        Text("${step.done} / ${step.total}", color = if (step.finished) Palette.accent else Palette.muted, fontSize = 14.sp)
                    }
                    ProgressLine(step.done.toFloat() / step.total, Modifier.padding(top = 8.dp))
                }
            }
        }
        val next = steps.find { it.left > 0 }
        when {
            next != null -> Button("S'entraîner", { nav.openPart(next.key) }, Modifier.fillMaxWidth())
            steps.isNotEmpty() -> Text("Entraînement du jour terminé.", color = Palette.accent, fontSize = 14.sp)
            planning.training.isEmpty() -> Button("Choisir un programme", { nav.openTab(Tab.Learn) }, Modifier.fillMaxWidth(), ghost = true)
            else -> Text("Rien à faire aujourd'hui.", color = Palette.muted, fontSize = 14.sp)
        }
    }
}
