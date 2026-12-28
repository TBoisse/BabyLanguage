package com.babylanguage.app.ui.screens

import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.data.Api
import com.babylanguage.app.R
import com.babylanguage.app.data.Session
import com.babylanguage.app.data.userMessage
import com.babylanguage.app.ui.Palette
import com.babylanguage.app.ui.components.Button
import com.babylanguage.app.ui.components.ErrorText
import com.babylanguage.app.ui.components.Input
import kotlinx.coroutines.launch

@Composable
fun LoginScreen(session: Session) {
    val scope = rememberCoroutineScope()
    var register by rememberSaveable { mutableStateOf(false) }
    var name by rememberSaveable { mutableStateOf("") }
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }

    fun submit() = scope.launch {
        busy = true
        error = null
        try {
            if (register) session.register(name.trim(), email.trim(), password) else session.signIn(email.trim(), password)
        } catch (e: Exception) {
            error = e.userMessage
        } finally {
            busy = false
        }
    }

    Column(
        Modifier.fillMaxSize().systemBarsPadding().imePadding().padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Column(Modifier.widthIn(max = 380.dp).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Image(painterResource(R.drawable.logo), contentDescription = null, Modifier.align(Alignment.CenterHorizontally).size(64.dp))
            Text(
                "BABYLANGUAGE",
                color = Palette.accent,
                letterSpacing = 4.sp,
                fontWeight = FontWeight.SemiBold,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().padding(bottom = 20.dp),
            )
            if (register) Input(name, { name = it }, "Prénom")
            Input(email, { email = it }, "E-mail", keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email))
            Input(password, { password = it }, "Mot de passe", password = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
            ErrorText(error)
            Button(
                if (register) "Créer le compte" else "Se connecter",
                { submit() },
                Modifier.fillMaxWidth(),
                enabled = !busy && email.isNotBlank() && password.isNotEmpty() && (!register || name.isNotBlank()),
            )
            Text(
                if (register) "J'ai déjà un compte" else "Créer un compte",
                color = Palette.muted,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp).clickable { register = !register },
            )
            Text(Api.baseUrl, color = Palette.line, fontSize = 11.sp, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(top = 20.dp))
        }
    }
}
