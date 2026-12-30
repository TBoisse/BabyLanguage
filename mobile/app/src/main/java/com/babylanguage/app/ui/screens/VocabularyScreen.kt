// Vocabulary: words of the source language by frequency, as a grid of coloured blocks, with search,
// state filters, infinite scroll and the "⋯" menu.

package com.babylanguage.app.ui.screens

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.dropShadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.graphics.shadow.Shadow
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.DpOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.Coverage
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Word
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.AppIcon
import com.babylanguage.app.ui.components.Chip
import com.babylanguage.app.ui.components.Empty
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Input
import com.babylanguage.app.ui.components.LineIcon
import com.babylanguage.app.ui.components.Loading
import com.babylanguage.app.ui.components.Logo
import com.babylanguage.app.ui.components.PageTitle
import com.babylanguage.app.ui.components.StateLegend
import com.babylanguage.app.ui.components.WordMenu
import com.babylanguage.app.ui.components.rememberWordMenu
import com.babylanguage.app.ui.components.wordBlocks
import com.babylanguage.app.ui.components.wordColumns
import java.net.URLEncoder
import java.util.Locale
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.filter
import kotlinx.coroutines.launch

private const val PAGE = 100
private const val SEARCH_DELAY = 350L

private val FILTERS = listOf(
    "" to "Tous",
    "unknown" to "Inconnus",
    "seen" to "Vus",
    "to_learn" to "À apprendre",
    "learning" to "En cours",
    "known" to "Appris",
)

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun VocabularyScreen(session: Session, nav: NavHostController) {
    val profile = session.profile ?: return
    val scope = rememberCoroutineScope()
    var query by rememberSaveable { mutableStateOf("") }
    var status by rememberSaveable { mutableStateOf("") }
    var typing by remember { mutableStateOf(false) } // the search waits for a pause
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

    // New search / filter / profile: reload; a newer one cancels this one.
    LaunchedEffect(profile.id, status, query, typing) {
        moreJob?.cancel()
        if (typing) delay(SEARCH_DELAY)
        val page = fetch(0)
        if (page != null) {
            words = page
            done = page.size < PAGE
            // Results from their first line, without going back up to the title.
            if (listState.firstVisibleItemIndex > FILTERS_INDEX) listState.scrollToItem(FILTERS_INDEX)
        }
        loading = false
    }
    LaunchedEffect(profile.id) { loadCoverage() }

    // Infinite scroll: next page when the last rows become visible.
    LaunchedEffect(listState, profile.id) {
        snapshotFlow { listState.layoutInfo.run { (visibleItemsInfo.lastOrNull()?.index ?: 0) to totalItemsCount } }
            .distinctUntilChanged()
            .filter { (last, total) -> words.isNotEmpty() && last >= total - 10 }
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

    BoxWithConstraints(Modifier.fillMaxSize()) {
        val columns = wordColumns(maxWidth)
        val rows = remember(words, columns) { words.chunked(columns) }
        LazyColumn(Modifier.fillMaxSize(), listState, contentPadding = PaddingValues(bottom = 16.dp)) {
            item { Header(ideographic = session.languages[profile.sourceLang]?.ideographic == true) }
            item { coverage?.takeIf { it.total > 0 }?.let { CoverageBar(it) } }
            stickyHeader { // FILTERS_INDEX
                Column(
                    Modifier.fillMaxWidth().background(Palette.primary.copy(alpha = 0.95f)).padding(top = 8.dp, bottom = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Input(
                        query,
                        {
                            query = it
                            typing = true
                        },
                        "Rechercher",
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                        leadingIcon = AppIcon.Search,
                        onDone = { typing = false },
                    )
                    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        FILTERS.forEach { (value, label) ->
                            Chip(label, status == value) {
                                status = value
                                typing = false
                            }
                        }
                    }
                    ErrorText(error ?: menu.error)
                }
            }
            wordBlocks(rows, columns) { menu.open(it) }
            if (loading) {
                item { Loading(Modifier.fillMaxWidth().padding(vertical = 32.dp)) }
            } else if (words.isEmpty()) {
                item { Empty("Aucun mot.") }
            }
        }
        // Shown once the page is scrolled by half a screen.
        val scrolled by remember(listState) {
            derivedStateOf {
                listState.firstVisibleItemIndex > 0 || listState.firstVisibleItemScrollOffset > listState.layoutInfo.viewportSize.height / 2
            }
        }
        if (scrolled) BackToTop(Modifier.align(Alignment.BottomEnd)) { scope.launch { listState.animateScrollToItem(0) } }
    }
    WordMenu(menu, profile.id)
}

/** Green square with a thick arrow, 24 dp from the edges (the pages already have a margin of 16 dp). */
@Composable
private fun BackToTop(modifier: Modifier, onClick: () -> Unit) {
    Box(
        modifier
            .padding(end = 8.dp, bottom = 24.dp)
            .dropShadow(RectangleShape, Shadow(radius = 12.dp, color = Color.Black.copy(alpha = 0.5f), offset = DpOffset(0.dp, 4.dp)))
            .size(48.dp)
            .background(Palette.accent)
            .clickable(role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { LineIcon(AppIcon.Top, Palette.primary, 24.dp, "Remonter en haut de la page") }
}

private const val FILTERS_INDEX = 2 // after the header and the coverage

@Composable
private fun Header(ideographic: Boolean) {
    Column(Modifier.padding(bottom = 24.dp)) {
        Logo()
        PageTitle("Du plus au moins fréquent")
        Text(
            "Chaque bloc donne le rang du mot, sa ${if (ideographic) "lecture, sa " else ""}traduction et vos rencontres. " +
                "Sa couleur indique où vous en êtes.",
            color = Palette.muted,
            fontSize = 14.sp,
            modifier = Modifier.padding(top = 16.dp, bottom = 4.dp),
        )
        StateLegend()
    }
}

/** Share of seen / being learned / learned words among the most frequent ones. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun CoverageBar(c: Coverage) {
    fun percent(n: Int) = String.format(Locale.FRANCE, "%.1f %%", 100.0 * n / c.total)

    Column(Modifier.padding(bottom = 8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(16.dp), itemVerticalAlignment = Alignment.Bottom) {
            CoverageItem(percent(c.seen), "vus", Palette.red)
            CoverageItem(percent(c.toLearn + c.learning), "à apprendre + en cours", Palette.softOrange)
            CoverageItem(percent(c.known), "appris", Palette.accent)
            Text("${c.total} premiers mots", color = Palette.faint, fontSize = 12.sp, textAlign = TextAlign.End, modifier = Modifier.weight(1f))
        }
        Row(Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)).background(Palette.line)) {
            listOf(c.seen to Palette.strongRed, c.toLearn to Palette.orange, c.learning to Palette.yellow, c.known to Palette.accent)
                .filter { it.first > 0 }
                .forEach { (n, color) -> Box(Modifier.weight(n.toFloat()).fillMaxHeight().background(color)) }
            val rest = c.total - c.seen - c.toLearn - c.learning - c.known
            if (rest > 0) Spacer(Modifier.weight(rest.toFloat()))
        }
    }
}

@Composable
private fun CoverageItem(value: String, label: String, color: Color) {
    Text(
        buildAnnotatedString {
            withStyle(SpanStyle(fontSize = 18.sp, fontWeight = FontWeight.SemiBold)) { append(value) }
            append(" $label")
        },
        color = color,
        fontSize = 14.sp,
    )
}
