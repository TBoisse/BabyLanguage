// Session: auth token, account, profiles and the active profile, shared by every screen.

package com.babylanguage.app.data

import android.app.Application
import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.edit
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.time.ZoneId

class Session(application: Application) : AndroidViewModel(application) {
    // App-private storage (not readable by other apps).
    private val prefs = application.getSharedPreferences("babylanguage", Context.MODE_PRIVATE)

    var ready by mutableStateOf(false)
        private set
    var signedIn by mutableStateOf(false)
        private set
    var account by mutableStateOf<Account?>(null)
        private set
    var profiles by mutableStateOf<List<Profile>>(emptyList())
        private set
    var languages by mutableStateOf<Map<String, Language>>(emptyMap())
        private set
    private var profileId by mutableStateOf<Int?>(null)

    val profile: Profile? get() = profiles.find { it.id == profileId }

    fun languageName(code: String): String = languages[code]?.name ?: code

    init {
        viewModelScope.launch {
            val token = prefs.getString(TOKEN_KEY, null)
            if (token != null) {
                try {
                    start(token)
                } catch (_: Exception) {
                    Api.token = null // expired token or server unreachable: back to the login screen
                }
            }
            ready = true
        }
    }

    /** Reloads account, profiles and languages (after creating/deleting/editing a profile). */
    suspend fun refresh() = coroutineScope {
        val me = async { Api.get<Account>("/auth/me") }
        val list = async { Api.get<List<Profile>>("/profiles") }
        val langs = async { Api.get<List<Language>>("/languages") }
        // Everything is received before anything changes: `profile` must not be null meanwhile.
        awaitAll(me, list, langs)
        account = me.await()
        profiles = list.await()
        languages = langs.await().associateBy { it.code }
        val saved = prefs.getInt(PROFILE_KEY, -1)
        profileId = (profiles.find { it.id == saved } ?: profiles.firstOrNull())?.id
    }

    private suspend fun start(token: String) {
        Api.token = token
        refresh()
        signedIn = true
    }

    suspend fun signIn(email: String, password: String) {
        val body = buildJsonObject {
            put("email", email)
            put("password", password)
        }
        authenticate(Api.send<TokenResponse>("/auth/login", body = body))
    }

    suspend fun register(name: String, email: String, password: String) {
        val body = buildJsonObject {
            put("email", email)
            put("password", password)
            put("display_name", name)
            put("timezone", ZoneId.systemDefault().id)
        }
        authenticate(Api.send<TokenResponse>("/auth/register", body = body))
    }

    private suspend fun authenticate(response: TokenResponse) {
        prefs.edit { putString(TOKEN_KEY, response.accessToken) }
        start(response.accessToken)
    }

    fun signOut() {
        prefs.edit { remove(TOKEN_KEY) }
        Api.token = null
        signedIn = false
        account = null
        profiles = emptyList()
        profileId = null
    }

    /** Everything the account holds is deleted by the server. */
    suspend fun deleteAccount() {
        Api.call("/auth/me", "DELETE")
        signOut()
    }

    fun selectProfile(id: Int) {
        profileId = id
        prefs.edit { putInt(PROFILE_KEY, id) }
    }

    private companion object {
        const val TOKEN_KEY = "token"
        const val PROFILE_KEY = "profile"
    }
}
