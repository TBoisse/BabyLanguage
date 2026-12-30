// Voice of the phone (listening exercises) and recording of a sentence (speaking exercises).

package com.babylanguage.app.data

import android.content.Context
import android.media.MediaRecorder
import android.os.Build
import android.os.Bundle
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

    private var warming = false // the silent text of `warmUp` may still be playing

    /** Error to show when nothing can be read, or null; chooses the voice. */
    private fun problem(): String? {
        if (status != TextToSpeech.SUCCESS) return "Aucune synthèse vocale sur cet appareil"
        val tags = if (language == "nb") listOf("nb-NO", "no-NO") else listOf(language)
        return if (tags.none { engine.setLanguage(Locale.forLanguageTag(it)) >= TextToSpeech.LANG_AVAILABLE }) NO_VOICE else null
    }

    /** Loads the voice with a silent text, before the first sentence. Returns an error to show, or null. */
    fun warmUp(): String? {
        if (status == null) return null // `speak` tells if it never starts
        problem()?.let { return it }
        val silent = Bundle().apply { putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, 0f) }
        warming = engine.speak(".", TextToSpeech.QUEUE_FLUSH, silent, "silent") == TextToSpeech.SUCCESS
        return null
    }

    /** Returns an error to show, or null when the sentence is about to be played. */
    fun speak(text: String, onStart: () -> Unit, onError: () -> Unit): String? {
        if (status == null) return "La voix se prépare, réessayer dans un instant"
        if (engine.isSpeaking && !warming) return null
        warming = false
        problem()?.let { return it }
        engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String?) {
                if (id == SENTENCE) main.post(onStart)
            }

            override fun onDone(id: String?) = Unit

            @Suppress("OVERRIDE_DEPRECATION") // still abstract
            override fun onError(id: String?) {
                if (id == SENTENCE) main.post(onError)
            }
        })
        val queued = engine.speak(text, TextToSpeech.QUEUE_FLUSH, null, SENTENCE)
        return if (queued == TextToSpeech.SUCCESS) null else "Lecture impossible"
    }

    fun release() = engine.shutdown()

    companion object {
        /** The caller names the language. */
        const val NO_VOICE = "Aucune voix"
        private const val SENTENCE = "sentence"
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

    /** Loudest level (0 to 1) since the last call; 0 when nothing new was measured. */
    fun level(): Float = try {
        (recorder?.maxAmplitude ?: 0) / 32_767f
    } catch (_: RuntimeException) {
        0f
    }

    /** The recording, to be deleted by the caller, or null when it is too short to hold anything. */
    fun stop(): File? {
        val current = recorder ?: return null
        return try {
            current.stop()
            file.also { file = null } // kept by `cancel`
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

/** Follows the levels of a recording: which ones are a voice, and since when there is none. */
class VoiceDetector {
    val levels = mutableListOf<Float>()
    val voiced = mutableListOf<Boolean>()
    private var noise: Float? = null // background level: falls at once, rises very slowly
    private var missing = 0
    private var lastVoice: Long? = null

    val heard: Boolean get() = lastVoice != null

    fun add(measured: Float, now: Long) {
        // The recorder has nothing new from time to time: this is not a silence.
        missing = if (measured > 0f) 0 else missing + 1
        val level = if (measured > 0f || missing > MAX_MISSING) measured else levels.lastOrNull() ?: 0f
        if (measured > 0f) {
            val before = noise
            noise = if (before == null || level < before) level else before + (level - before) * 0.001f
        }
        val voice = level > maxOf(MIN_VOICE, (noise ?: 0f) * 3)
        if (voice) lastVoice = now
        levels += level
        voiced += voice
    }

    /** The silence before the first word does not count: time to read the sentence. */
    fun silentFor(now: Long): Long = lastVoice?.let { now - it } ?: 0

    private companion object {
        const val MIN_VOICE = 0.03f // peak under which nothing is a voice
        const val MAX_MISSING = 4
    }
}
