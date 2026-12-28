// Minimal client for the BabyLanguage JSON API (Bearer auth).

package com.babylanguage.app.data

import android.content.ContentResolver
import android.net.Uri
import com.babylanguage.app.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.Call
import okhttp3.Callback
import okhttp3.MediaType
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okio.BufferedSink
import okio.source
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/** Error shown to the user as is: `message` is in French. `status` 0 = network failure. */
class ApiException(val status: Int, message: String) : Exception(message)

object Api {
    /** Server address, set at build time (`api.url` in local.properties). */
    val baseUrl: String = BuildConfig.API_URL

    @Volatile
    var token: String? = null

    val json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
    }

    private val jsonType = "application/json".toMediaType()

    // Long timeouts: video uploads and YouTube extractions can take minutes.
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(300, TimeUnit.SECONDS)
        .writeTimeout(300, TimeUnit.SECONDS)
        .build()

    /** Performs a request and returns the raw JSON body ("" for 204). */
    suspend fun call(path: String, method: String = "GET", body: JsonElement? = null, multipart: RequestBody? = null): String {
        val requestBody = multipart ?: body?.toString()?.toRequestBody(jsonType)
        val builder = Request.Builder().url("$baseUrl/api$path")
            .method(method, requestBody ?: if (method == "GET" || method == "DELETE") null else ByteArray(0).toRequestBody())
        token?.let { builder.header("Authorization", "Bearer $it") }
        val response = try {
            client.newCall(builder.build()).await()
        } catch (e: IOException) {
            throw ApiException(0, "Serveur injoignable")
        }
        return response.use {
            val text = withContext(Dispatchers.IO) { it.body?.string().orEmpty() }
            if (!it.isSuccessful) throw ApiException(it.code, errorMessage(text))
            text
        }
    }

    suspend inline fun <reified T> get(path: String): T = json.decodeFromString(call(path))

    suspend inline fun <reified T> send(path: String, method: String = "POST", body: JsonElement? = null): T =
        json.decodeFromString(call(path, method, body))

    /** FastAPI errors: `detail` is a string, or a list of `{msg}` for validation errors. */
    private fun errorMessage(text: String): String = try {
        when (val detail = json.parseToJsonElement(text).jsonObject["detail"]) {
            is JsonPrimitive -> detail.contentOrNull ?: "Erreur"
            is JsonArray -> (detail.firstOrNull() as? JsonObject)?.get("msg")?.jsonPrimitive?.contentOrNull ?: "Erreur"
            else -> "Erreur"
        }
    } catch (_: Exception) {
        "Erreur"
    }

    /** Multipart file part streamed from a content URI (no copy in memory). */
    fun uriBody(resolver: ContentResolver, uri: Uri, type: MediaType?, size: Long?): RequestBody = object : RequestBody() {
        override fun contentType() = type
        override fun contentLength() = size ?: -1
        override fun writeTo(sink: BufferedSink) {
            val stream = resolver.openInputStream(uri) ?: throw IOException("Fichier illisible")
            stream.source().use { sink.writeAll(it) }
        }
    }

    fun multipart(vararg parts: Pair<String, Any>): RequestBody {
        val builder = MultipartBody.Builder().setType(MultipartBody.FORM)
        for ((name, value) in parts) {
            when (value) {
                is String -> builder.addFormDataPart(name, value)
                is FilePart -> builder.addFormDataPart(name, value.name, value.body)
            }
        }
        return builder.build()
    }

    class FilePart(val name: String, val body: RequestBody)
}

private suspend fun Call.await(): Response = suspendCancellableCoroutine { continuation ->
    enqueue(object : Callback {
        override fun onResponse(call: Call, response: Response) = continuation.resume(response)
        override fun onFailure(call: Call, e: IOException) {
            if (!continuation.isCancelled) continuation.resumeWithException(e)
        }
    })
    continuation.invokeOnCancellation { cancel() }
}

/** Message of any failure, for display. */
val Throwable.userMessage: String get() = (this as? ApiException)?.message ?: message ?: "Erreur"
