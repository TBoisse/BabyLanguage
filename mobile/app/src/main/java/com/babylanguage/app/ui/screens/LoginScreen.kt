// Sign-in and registration: first screen of the app (the introduction page is on the website only).

package com.babylanguage.app.ui.screens

import android.provider.Settings
import android.util.Patterns
import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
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
import androidx.compose.ui.autofill.ContentType
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.contentType
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.R
import com.babylanguage.app.data.ApiException
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.Button
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** Hello in each of the languages. */
private val GREETINGS = listOf("¡Hola!", "こんにちは", "Ciao!", "Bonjour !", "Γεια σου!", "Hello!", "Привет!", "Olá!", "Hei!")
private const val GREETING_MS = 2200L

/** Rules of the password of a new account, checked by the server too. */
private val PASSWORD_RULES = listOf<Pair<String, (String) -> Boolean>>(
    "8 caractères" to { it.codePointCount(0, it.length) >= 8 },
    "1 chiffre" to { text -> text.any { it in '0'..'9' } },
    "1 caractère spécial" to { text -> text.codePoints().anyMatch { !Character.isLetterOrDigit(it) && !Character.isWhitespace(it) && !Character.isSpaceChar(it) } },
)

@Composable
fun LoginScreen(session: Session) {
    val scope = rememberCoroutineScope()
    var register by rememberSaveable { mutableStateOf(false) }
    var name by rememberSaveable { mutableStateOf("") }
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    val ready = email.isNotBlank() && password.isNotEmpty() &&
        (!register || (name.isNotBlank() && PASSWORD_RULES.all { (_, rule) -> rule(password) }))

    fun submit() {
        if (busy || !ready) return
        if (!Patterns.EMAIL_ADDRESS.matcher(email.trim()).matches()) {
            error = "E-mail invalide."
            return
        }
        busy = true
        error = null
        scope.launch {
            try {
                if (register) session.register(name.trim(), email.trim(), password) else session.signIn(email.trim(), password)
            } catch (e: ApiException) {
                error = e.userMessage
            } finally {
                busy = false
            }
        }
    }

    Column(
        Modifier.fillMaxSize().systemBarsPadding().imePadding().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
    ) {
        Row(Modifier.fillMaxWidth().height(64.dp), verticalAlignment = Alignment.CenterVertically) {
            Image(painterResource(R.drawable.logo), "BabyLanguage", Modifier.size(36.dp))
            Spacer(Modifier.weight(1f))
            Button(
                if (register) "J'ai déjà un compte" else "Créer un compte",
                {
                    register = !register
                    error = null
                },
                ghost = true,
            )
        }
        Greeting(Modifier.padding(top = 32.dp))
        Text(
            if (register) "Créez votre compte, puis choisissez votre langue." else "Reprenez là où vous en étiez.",
            color = Palette.muted,
            fontSize = 20.sp,
            lineHeight = 28.sp,
            modifier = Modifier.padding(top = 16.dp, bottom = 32.dp).semantics { heading() },
        )
        HorizontalDivider(color = Palette.line)
        if (register) {
            Field("Prénom", name, { name = it.take(80) }, ContentType.PersonFirstName, KeyboardOptions(KeyboardCapitalization.Words, imeAction = ImeAction.Next))
        }
        Field("E-mail", email, { email = it }, ContentType.EmailAddress, KeyboardOptions(keyboardType = KeyboardType.Email, imeAction = ImeAction.Next))
        key(register) { // hidden again
            Field(
                "Mot de passe",
                password,
                { password = it.take(128) },
                if (register) ContentType.NewPassword else ContentType.Password,
                KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                password = true,
                onDone = ::submit,
            )
        }
        if (register) Rules(password)
        if (error != null) Text(error.orEmpty(), color = Palette.red, fontSize = 14.sp, modifier = Modifier.padding(top = 32.dp))
        Button(
            if (register) "Créer mon compte" else "Se connecter",
            ::submit,
            Modifier.padding(top = if (error != null) 16.dp else 32.dp, bottom = 32.dp),
            enabled = ready && !busy,
        )
    }
}

/** Changes language regularly, unless the animations of the phone are switched off. */
@Composable
private fun Greeting(modifier: Modifier) {
    val resolver = LocalContext.current.contentResolver
    var index by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) {
        if (Settings.Global.getFloat(resolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f) return@LaunchedEffect
        while (true) {
            delay(GREETING_MS)
            index = (index + 1) % GREETINGS.size
        }
    }
    Crossfade(GREETINGS[index], modifier.fillMaxWidth().clearAndSetSemantics {}, tween(400), label = "greeting") {
        Text(it, color = Palette.accent, fontSize = 48.sp, lineHeight = 60.sp, letterSpacing = (-2.4).sp, fontWeight = FontWeight.ExtraBold, maxLines = 1, softWrap = false)
    }
}

/** Label and value on one line, between two rules. */
@Composable
private fun Field(
    label: String,
    value: String,
    onValueChange: (String) -> Unit,
    type: ContentType, // for the password manager of the phone
    keyboardOptions: KeyboardOptions,
    password: Boolean = false,
    onDone: (() -> Unit)? = null,
) {
    val interaction = remember { MutableInteractionSource() }
    val focused by interaction.collectIsFocusedAsState()
    val focus = remember { FocusRequester() }
    var shown by remember { mutableStateOf(false) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        Text(
            label,
            color = Palette.text,
            fontWeight = FontWeight.ExtraBold,
            maxLines = 1,
            softWrap = false,
            modifier = Modifier
                .widthIn(min = 112.dp)
                .clickable(remember { MutableInteractionSource() }, indication = null) { focus.requestFocus() }
                .clearAndSetSemantics {} // read with the field
                .padding(vertical = 16.dp),
        )
        BasicTextField(
            value,
            onValueChange,
            Modifier.weight(1f).focusRequester(focus).semantics {
                contentType = type
                contentDescription = label
            },
            singleLine = true,
            textStyle = TextStyle(color = Palette.text, fontSize = 16.sp),
            cursorBrush = SolidColor(Palette.accent),
            visualTransformation = if (password && !shown) PasswordVisualTransformation() else VisualTransformation.None,
            keyboardOptions = keyboardOptions,
            keyboardActions = KeyboardActions {
                onDone?.invoke()
                defaultKeyboardAction(keyboardOptions.imeAction)
            },
            interactionSource = interaction,
            decorationBox = { inner -> Box(Modifier.padding(vertical = 16.dp)) { inner() } },
        )
        if (password) {
            Text(
                if (shown) "Masquer" else "Afficher",
                color = Palette.muted,
                fontSize = 14.sp,
                modifier = Modifier.clickable(role = Role.Button) { shown = !shown }.padding(vertical = 16.dp),
            )
        }
    }
    HorizontalDivider(color = if (focused) Palette.accent else Palette.line)
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Rules(password: String) {
    FlowRow(Modifier.padding(top = 16.dp), Arrangement.spacedBy(16.dp), Arrangement.spacedBy(4.dp)) {
        PASSWORD_RULES.forEach { (label, rule) ->
            val ok = rule(password)
            Row(
                Modifier.semantics(mergeDescendants = true) { stateDescription = if (ok) "rempli" else "manquant" },
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Box(Modifier.size(12.dp).background(if (ok) Palette.accent else Palette.off))
                Text(label, color = if (ok) Palette.accent else Palette.muted, fontSize = 14.sp)
            }
        }
    }
}
