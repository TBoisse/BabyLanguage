package com.babylanguage.app

import android.graphics.Color.TRANSPARENT
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.LocalActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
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
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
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
import com.babylanguage.app.data.Part
import com.babylanguage.app.data.Planning
import com.babylanguage.app.data.Profile
import com.babylanguage.app.data.Session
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
fun NavHostController.openPart(key: String) {
    if (currentDestination?.route != Tab.Learn.route) openTab(Tab.Learn)
    navigate("train/$key") { popUpTo(Tab.Learn.route) }
}

/** From another tab: the list of the parts, never an exercise left open. */
fun NavHostController.openLearn() {
    openTab(Tab.Learn)
    openTraining()
}

/** List of the parts of the training, once one is finished. */
fun NavHostController.openTraining() {
    popBackStack(Tab.Learn.route, inclusive = false)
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
    val route = entry?.destination?.route.orEmpty()
    val noProfile = session.profile == null
    // The other pages belong to a tab, like on the website.
    val currentTab = when {
        noProfile -> Tab.Profile
        route.startsWith("train/") -> Tab.Learn
        route.startsWith("extraction/") -> Tab.Extract
        else -> Tab.entries.find { it.route == route } ?: Tab.Planning
    }

    Scaffold(
        containerColor = Palette.primary,
        bottomBar = {
            BottomBar(currentTab) { tab ->
                if (noProfile) return@BottomBar // to be created first
                // Tab of the page displayed: back to its first page.
                if (tab != currentTab || !nav.popBackStack(tab.route, inclusive = false)) nav.openTab(tab)
            }
        },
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
            composable(Tab.Planning.route) { NeedsProfile(session) { PlanningScreen(session, nav) } }
            composable(Tab.Extract.route) { NeedsProfile(session) { ExtractScreen(session, nav) } }
            composable(Tab.Vocabulary.route) { NeedsProfile(session) { VocabularyScreen(session, nav) } }
            composable(Tab.Learn.route) { NeedsProfile(session) { LearnScreen(session, nav) } }
            composable(Tab.Profile.route) {
                // Nothing to go back to without a profile: "back" leaves the app.
                val activity = LocalActivity.current
                BackHandler(enabled = noProfile) { activity?.finish() }
                ProfileScreen(session)
            }
            composable("train/{part}", arguments = listOf(navArgument("part") { type = NavType.StringType })) {
                NeedsProfile(session) {
                    when (val part = Part.of(it.arguments!!.getString("part").orEmpty())) {
                        null -> Unit
                        Part.Vocabulary -> StudyScreen(session, nav)
                        else -> ExerciseScreen(session, nav, part)
                    }
                }
            }
            composable("extraction/{id}", arguments = listOf(navArgument("id") { type = NavType.IntType })) {
                NeedsProfile(session) { ExtractionScreen(session, nav, it.arguments!!.getInt("id")) }
            }
        }
        // After the NavHost, which must have set the graph.
        LaunchedEffect(noProfile) { if (noProfile) nav.openTab(Tab.Profile) }
    }
}

/** Until the account has a profile, every page is the one where it is created, like on the website. */
@Composable
private fun NeedsProfile(session: Session, page: @Composable () -> Unit) {
    if (session.profile == null) ProfileScreen(session) else page()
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
