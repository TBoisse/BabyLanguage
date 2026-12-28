// Vocabulary: words of the source language by frequency, with search, state filters,
// infinite scroll and the "⋯" menu.

package com.babylanguage.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.Tab
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.Coverage
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Word
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.openTab
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.AppIcon
import com.babylanguage.app.ui.components.Chip
import com.babylanguage.app.ui.components.Empty
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Input
import com.babylanguage.app.ui.components.LineIcon
import com.babylanguage.app.ui.components.Loading
import com.babylanguage.app.ui.components.NoProfile
import com.babylanguage.app.ui.components.WordMenu
import com.babylanguage.app.ui.components.WordRow
import com.babylanguage.app.ui.components.rememberWordMenu
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.filter
import kotlinx.coroutines.launch
import java.net.URLEncoder
import java.util.Locale

private const val PAGE = 100
private val FILTERS = listOf(
    "" to "Tous",
    "unknown" to "Inconnus",
    "seen" to "Vus",
    "to_learn" to "À apprendre",
    "learning" to "En cours",
    "known" to "Appris",
)

@Composable
fun VocabularyScreen(session: Session, nav: NavHostController) {
    val profile = session.profile ?: return NoProfile { nav.openTab(Tab.Profile) }
    val scope = rememberCoroutineScope()
    var query by rememberSaveable { mutableStateOf("") }
    var status by rememberSaveable { mutableStateOf("") }
    var words by remember { mutableStateOf<List<Word>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var done by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var coverage by remember { mutableStateOf<Coverage?>(null) }
    var moreJob by remember { mutableStateOf<Job?>(null) }
    val listState = rememberLazyListState()

    suspend fun fetch(offset: Int): List<Word>? {
        val params = buildString {
            append("offset=$offset&limit=$PAGE")
            if (status.isNotEmpty()) append("&status=$status")
            if (query.isNotBlank()) append("&q=${URLEncoder.encode(query.trim(), "UTF-8")}")
        }
        return try {
            Api.get<List<Word>>("/profiles/${profile.id}/words?$params").also { error = null }
        } catch (e: Exception) {
            error = e.userMessage
            null
        }
    }

    fun loadCoverage() = scope.launch {
        runCatching { coverage = Api.get<Coverage>("/profiles/${profile.id}/coverage") }
    }

    // New search / filter / profile: reload from the top (search is debounced; a newer search cancels this one).
    LaunchedEffect(profile.id, status, query) {
        moreJob?.cancel()
        if (query.isNotEmpty()) delay(350)
        val page = fetch(0)
        if (page != null) {
            words = page
            done = page.size < PAGE
            listState.scrollToItem(0)
        }
        loading = false
    }
    LaunchedEffect(profile.id) { loadCoverage() }

    // Infinite scroll: next page when the last rows become visible.
    LaunchedEffect(listState, profile.id) {
        snapshotFlow { listState.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: 0 }
            .distinctUntilChanged()
            .filter { words.isNotEmpty() && it >= words.size - 20 }
            .collect {
                if (done || moreJob?.isActive == true) return@collect
                moreJob = scope.launch {
                    val page = fetch(words.size) ?: return@launch
                    done = page.size < PAGE
                    words = words + page
                }
            }
    }

    val menu = rememberWordMenu { updated ->
        words = words.map { if (it.lemmaId == updated.lemmaId) updated else it }
        loadCoverage()
    }

    Column(Modifier.fillMaxSize()) {
        coverage?.takeIf { it.total > 0 }?.let { CoverageBar(it) }
        Column(Modifier.padding(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Input(
                query,
                { query = it },
                "Rechercher",
                leadingIcon = { LineIcon(AppIcon.Search, Palette.faint, 16.dp) },
            )
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                FILTERS.forEach { (value, label) -> Chip(label, status == value) { status = value } }
            }
            ErrorText(error ?: menu.error)
        }
        if (loading) {
            Loading()
        } else {
            LazyColumn(
                state = listState,
                verticalArrangement = Arrangement.spacedBy(4.dp),
                contentPadding = PaddingValues(bottom = 16.dp),
            ) {
                items(words, key = { it.lemmaId }) { word -> WordRow(word) { menu.open(it) } }
                if (words.isEmpty()) item { Empty("Aucun mot.") }
            }
        }
    }
    WordMenu(menu, profile.id)
}

/** Share of seen / being learned / learned words among the most frequent ones. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun CoverageBar(c: Coverage) {
    fun percent(n: Int) = String.format(Locale.FRANCE, "%.1f %%", 100.0 * n / c.total)

    Column(Modifier.padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(16.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            CoverageItem(percent(c.seen), "vus", Palette.red)
            CoverageItem(percent(c.toLearn + c.learning), "à apprendre + en cours", Palette.orange)
            CoverageItem(percent(c.known), "appris", Palette.accent)
        }
        Row(Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)).background(Palette.line)) {
            listOf(c.seen to Palette.red, c.toLearn to Palette.orange, c.learning to Palette.yellow, c.known to Palette.accent)
                .filter { it.first > 0 }
                .forEach { (n, color) -> Box(Modifier.weight(n.toFloat()).fillMaxHeight().background(color)) }
            val rest = c.total - c.seen - c.toLearn - c.learning - c.known
            if (rest > 0) Box(Modifier.weight(rest.toFloat()).fillMaxHeight().background(Color.Transparent))
        }
        Text("${c.total} premiers mots", color = Palette.faint, fontSize = 11.sp, textAlign = TextAlign.End, modifier = Modifier.fillMaxWidth())
    }
}

@Composable
private fun CoverageItem(value: String, label: String, color: Color) {
    Text(
        buildAnnotatedString {
            withStyle(SpanStyle(fontSize = 17.sp, fontWeight = FontWeight.SemiBold)) { append(value) }
            append(" $label")
        },
        color = color,
        fontSize = 13.sp,
    )
}
