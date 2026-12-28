package com.babylanguage.app

import android.graphics.Color.TRANSPARENT
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.babylanguage.app.data.Api
import com.babylanguage.app.data.Part
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.Training
import com.babylanguage.app.ui.BabyLanguageTheme
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.AppIcon
import com.babylanguage.app.ui.components.LineIcon
import com.babylanguage.app.ui.components.Loading
import com.babylanguage.app.ui.screens.ExerciseScreen
import com.babylanguage.app.ui.screens.ExtractScreen
import com.babylanguage.app.ui.screens.ExtractionScreen
import com.babylanguage.app.ui.screens.LearnScreen
import com.babylanguage.app.ui.screens.LoginScreen
import com.babylanguage.app.ui.screens.PlanningScreen
import com.babylanguage.app.ui.screens.ProfileScreen
import com.babylanguage.app.ui.screens.StudyScreen
import com.babylanguage.app.ui.screens.VocabularyScreen

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(SystemBarStyle.dark(TRANSPARENT), SystemBarStyle.dark(TRANSPARENT))
        setContent {
            BabyLanguageTheme { App() }
        }
    }
}

/** The 5 tabs of the bottom bar. */
enum class Tab(val route: String, val icon: AppIcon, val title: String) {
    Planning("planning", AppIcon.Planning, "Planning"),
    Extract("extract", AppIcon.Extract, "Extraire"),
    Vocabulary("vocabulary", AppIcon.Vocabulary, "Vocabulaire"),
    Learn("learn", AppIcon.Learn, "Apprendre"),
    Profile("profile", AppIcon.Profile, "Profil"),
}

/** Switches tab like a bottom bar does: one entry per tab, state kept. */
fun NavHostController.openTab(tab: Tab) {
    navigate(tab.route) {
        popUpTo(graph.findStartDestination().id) { saveState = true }
        launchSingleTop = true
        restoreState = true
    }
}

fun NavHostController.openExtraction(id: Int) = navigate("extraction/$id")

/** Opens a part of the training; "back" returns to the list of the parts. */
fun NavHostController.openPart(key: String) = navigate("train/$key") { popUpTo(Tab.Learn.route) }

/** First unfinished part of today's training, or their list once everything is done. */
suspend fun NavHostController.openNextPart(profileId: Int) {
    val step = runCatching { Api.get<Training>("/profiles/$profileId/program") }.getOrNull()?.steps?.find { it.left > 0 }
    if (step != null) openPart(step.key) else popBackStack(Tab.Learn.route, inclusive = false)
}

@Composable
fun App(session: Session = viewModel()) {
    Box(Modifier.fillMaxSize().background(Palette.primary)) {
        when {
            !session.ready -> Loading()
            !session.signedIn -> LoginScreen(session)
            else -> SignedIn(session)
        }
    }
}

@Composable
private fun SignedIn(session: Session) {
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val route = entry?.destination?.route
    val currentTab = Tab.entries.find { it.route == route }

    Scaffold(
        containerColor = Palette.primary,
        topBar = { if (currentTab != null) Logo() },
        bottomBar = { if (currentTab != null) BottomBar(currentTab) { nav.openTab(it) } },
    ) { padding ->
        NavHost(
            nav,
            startDestination = Tab.Planning.route,
            modifier = Modifier
                .padding(padding)
                .consumeWindowInsets(padding)
                .imePadding()
                .padding(horizontal = 16.dp),
        ) {
            composable(Tab.Planning.route) { PlanningScreen(session, nav) }
            composable(Tab.Extract.route) { ExtractScreen(session, nav) }
            composable(Tab.Vocabulary.route) { VocabularyScreen(session, nav) }
            composable(Tab.Learn.route) { LearnScreen(session, nav) }
            composable(Tab.Profile.route) { ProfileScreen(session) }
            composable("train/{part}", arguments = listOf(navArgument("part") { type = NavType.StringType })) {
                when (val part = Part.of(it.arguments!!.getString("part").orEmpty())) {
                    null -> Unit
                    Part.Vocabulary -> StudyScreen(session, nav)
                    else -> ExerciseScreen(session, nav, part)
                }
            }
            composable("extraction/{id}", arguments = listOf(navArgument("id") { type = NavType.IntType })) {
                ExtractionScreen(session, nav, it.arguments!!.getInt("id"))
            }
        }
    }
}

@Composable
private fun Logo() {
    Box(Modifier.fillMaxWidth().statusBarsPadding().padding(top = 8.dp), contentAlignment = Alignment.Center) {
        Image(painterResource(R.drawable.logo), contentDescription = null, Modifier.size(36.dp))
    }
}

/** 5 icons on one line; the active icon is slightly bigger and shows its title. */
@Composable
private fun BottomBar(current: Tab, onSelect: (Tab) -> Unit) {
    Column(Modifier.background(Palette.primary).navigationBarsPadding()) {
        HorizontalDivider(color = Palette.line)
        Row(Modifier.fillMaxWidth().height(64.dp)) {
            Tab.entries.forEach { tab ->
                val active = tab == current
                Column(
                    Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .semantics { contentDescription = tab.title }
                        .clickable(remember { MutableInteractionSource() }, indication = null) { onSelect(tab) },
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    val color = if (active) Palette.accent else Palette.faint
                    LineIcon(tab.icon, color, if (active) 28.dp else 24.dp)
                    if (active) Text(tab.title, color = color, fontSize = 11.sp, fontWeight = FontWeight.Medium)
                }
            }
        }
    }
}
