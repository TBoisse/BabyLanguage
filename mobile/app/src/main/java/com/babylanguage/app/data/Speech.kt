// Voice of the phone (listening exercises) and recording of a sentence (speaking exercises).

package com.babylanguage.app.data

import android.content.Context
import android.media.MediaRecorder
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.io.File
import java.util.Locale

/** Reads sentences aloud; `release` it with the screen. Callbacks run on the main thread. */
class Speaker(context: Context, private val language: String) {
    private val main = Handler(Looper.getMainLooper())
    private var status: Int? = null // null: still starting
    private val engine = TextToSpeech(context.applicationContext) { main.post { status = it } }

    /** Returns an error to show, or null when the sentence is about to be played. */
    fun speak(text: String, onStart: () -> Unit, onError: () -> Unit): String? {
        when (status) {
            null -> return "La voix se prépare, réessayer dans un instant"
            TextToSpeech.SUCCESS -> Unit
            else -> return "Aucune synthèse vocale sur cet appareil"
        }
        if (engine.isSpeaking) return null
        val tags = if (language == "nb") listOf("nb-NO", "no-NO") else listOf(language)
        if (tags.none { engine.setLanguage(Locale.forLanguageTag(it)) >= TextToSpeech.LANG_AVAILABLE }) return NO_VOICE
        engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String?) {
                main.post(onStart)
            }

            override fun onDone(id: String?) = Unit

            @Suppress("OVERRIDE_DEPRECATION") // still abstract
            override fun onError(id: String?) {
                main.post(onError)
            }
        })
        val queued = engine.speak(text, TextToSpeech.QUEUE_FLUSH, null, "sentence")
        return if (queued == TextToSpeech.SUCCESS) null else "Lecture impossible"
    }

    fun release() = engine.shutdown()

    companion object {
        /** The caller names the language. */
        const val NO_VOICE = "Aucune voix"
    }
}

/** Records the microphone into a temporary file. The permission must have been granted. */
class Recorder(private val context: Context) {
    private var recorder: MediaRecorder? = null
    private var file: File? = null

    fun start() {
        val target = File.createTempFile("speech", ".m4a", context.cacheDir)
        file = target
        @Suppress("DEPRECATION")
        val created = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) MediaRecorder(context) else MediaRecorder()
        recorder = created
        try {
            created.setAudioSource(MediaRecorder.AudioSource.MIC)
            created.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            created.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            created.setAudioSamplingRate(44_100)
            created.setAudioEncodingBitRate(96_000)
            created.setOutputFile(target.path)
            created.prepare()
            created.start()
        } catch (e: Exception) { // microphone used by another app
            cancel()
            throw ApiException(0, "Enregistrement impossible")
        }
    }

    /** The recording, or null when it is too short to hold anything. */
    fun stop(): ByteArray? {
        val current = recorder ?: return null
        return try {
            current.stop()
            file?.readBytes()
        } catch (_: RuntimeException) { // stopped right after starting
            null
        } finally {
            cancel()
        }
    }

    fun cancel() {
        recorder?.release()
        recorder = null
        file?.delete()
        file = null
    }
}
