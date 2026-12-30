// Shapes returned by the FastAPI JSON API (src/babylanguage/api/schemas.py).

package com.babylanguage.app.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive

/** Values of `status`: unknown, seen, to_learn, learning, known. */
object Status {
    const val UNKNOWN = "unknown"
    const val SEEN = "seen"
    const val TO_LEARN = "to_learn"
    const val LEARNING = "learning"
    const val KNOWN = "known"
}

@Serializable
data class Word(
    @SerialName("lemma_id") val lemmaId: Int,
    val text: String,
    val reading: String? = null,
    val translation: String? = null,
    val status: String,
    val hidden: Boolean,
    val encounters: Int,
    val rank: Int? = null,
    @SerialName("in_source") val inSource: Int? = null,
) {
    /** Colour state: hidden wins over the status. */
    val state: String get() = if (hidden) "hidden" else status
}

@Serializable
data class Account(
    val id: Int,
    val email: String,
    @SerialName("display_name") val displayName: String,
    val timezone: String,
)

@Serializable
data class Language(val code: String, val name: String, val ideographic: Boolean)

@Serializable
data class Profile(
    val id: Int,
    @SerialName("source_lang") val sourceLang: String,
    @SerialName("target_lang") val targetLang: String,
    @SerialName("daily_known") val dailyKnown: Int,
    @SerialName("daily_learning") val dailyLearning: Int,
    // Parts of the training switched on.
    @SerialName("train_vocabulary") val trainVocabulary: Boolean = true,
    @SerialName("train_reading") val trainReading: Boolean = true,
    @SerialName("train_listening") val trainListening: Boolean = true,
    @SerialName("train_speaking") val trainSpeaking: Boolean = true,
    @SerialName("train_writing") val trainWriting: Boolean = true,
) {
    fun trains(part: Part): Boolean = when (part) {
        Part.Vocabulary -> trainVocabulary
        Part.Reading -> trainReading
        Part.Listening -> trainListening
        Part.Speaking -> trainSpeaking
        Part.Writing -> trainWriting
    }
}

/** Parts of the training, in the order they are done. */
enum class Part(val key: String, val label: String) {
    Vocabulary("vocabulary", "Vocabulaire"),
    Reading("reading", "Lire"),
    Listening("listening", "Écoute"),
    Speaking("speaking", "Parler"),
    Writing("writing", "Reconstruire"),
    ;

    companion object {
        fun of(key: String): Part? = entries.find { it.key == key }
    }
}

@Serializable
data class Extraction(
    val id: Int,
    @SerialName("source_type") val sourceType: String, // text | youtube | video | images
    val title: String, // displayed title: custom one, otherwise the first words of the text
    @SerialName("custom_title") val customTitle: String? = null,
    val status: String, // pending | processing | done | failed
    val error: String? = null,
    @SerialName("word_count") val wordCount: Int = 0,
) {
    val inProgress: Boolean get() = status == "pending" || status == "processing"
}

/** Page of the library, latest extractions first. */
@Serializable
data class Library(val items: List<Extraction>, val page: Int, val pages: Int)

@Serializable
data class ExtractionDetail(
    val id: Int,
    val title: String,
    @SerialName("custom_title") val customTitle: String? = null,
    val status: String,
    val error: String? = null,
    @SerialName("word_count") val wordCount: Int = 0,
    val words: List<Word> = emptyList(),
    /** `[[text, lemma_id | null], …]`: concatenated, they give back the whole text. */
    val segments: List<JsonArray>? = null,
    /** Japanese: for each segment, its pieces as `[text, hiragana reading | null]`. */
    val rubies: List<List<JsonArray>>? = null,
) {
    val inProgress: Boolean get() = status == "pending" || status == "processing"

    fun segmentPairs(): List<Pair<String, Int?>> = segments.orEmpty().map { item ->
        val id = item.getOrNull(1)?.takeIf { it !is JsonNull }?.jsonPrimitive?.intOrNull
        item[0].jsonPrimitive.content to id
    }

    /** Pieces of the whole text, one after the other: their length and their reading. */
    fun readings(): List<Pair<Int, String?>> =
        rubies.orEmpty().flatten().map { it[0].jsonPrimitive.content.length to it[1].jsonPrimitive.contentOrNull }
}

/** Text offered, not extracted yet. */
@Serializable
data class Sample(val key: String, val title: String, val text: String, val words: Int)

@Serializable
data class Samples(val level: String, val items: List<Sample>)

@Serializable
data class StudyCard(@SerialName("item_id") val itemId: Int, val word: Word, val kind: String)

@Serializable
data class Study(val day: String, val done: Int, val total: Int, val card: StudyCard? = null)

@Serializable
data class Progress(val done: Int, val total: Int)

/** Part of today's training; `overall`: over the whole program. */
@Serializable
data class Step(val key: String, val done: Int, val total: Int, val overall: Progress? = null) {
    val left: Int get() = maxOf(0, total - done)
    val finished: Boolean get() = total > 0 && left == 0
}

@Serializable
data class Program(
    @SerialName("level_name") val levelName: String,
    val day: Int, // goes past `duration` once the program is over
    val duration: Int,
)

@Serializable
data class Level(
    val level: String,
    val name: String,
    val texts: Int, // to choose
    @SerialName("per_day") val perDay: Map<String, Int>,
    @SerialName("reading_words") val readingWords: Int, // in a section to read
) {
    fun perDay(part: Part): Int = perDay[part.key] ?: 0
}

@Serializable
data class ProgramText(val id: Int, val title: String, val sentences: Int)

/** Page of the texts a program can use, latest first. */
@Serializable
data class ProgramTexts(val items: List<ProgramText>, val page: Int, val pages: Int)

/** Today's training or, when `choosing`, what is needed to start a program. */
@Serializable
data class Training(
    val program: Program? = null,
    val steps: List<Step> = emptyList(),
    val choosing: Boolean = false,
    val levels: List<Level> = emptyList(),
    val usable: Int = 0, // texts to choose from
    @SerialName("learn_parts") val learnParts: String = "buttons", // or "gauges" (A/B test, chosen by the server)
)

@Serializable
data class Exercise(
    @SerialName("item_id") val itemId: Int,
    val number: Int, // sent back with the answer
    @SerialName("done_today") val doneToday: Int,
    val quota: Int,
    @SerialName("attempts_left") val attemptsLeft: Int,
    @SerialName("listens_left") val listensLeft: Int,
    @SerialName("extraction_id") val extractionId: Int? = null,
    val title: String? = null,
    /** Reading: section of the text to read, like the segments of an extraction. */
    val segments: List<JsonArray>? = null,
    val rubies: List<List<JsonArray>>? = null,
    val sentence: String? = null,
    /** Writing: places of the sentence, null = to fill with one of `words`, otherwise a given word. */
    val places: List<String?> = emptyList(),
    val words: List<String> = emptyList(),
    /** Writing: punctuation around the sentence. */
    val opening: String = "",
    val closing: String = "",
)

@Serializable
data class Correction(
    val correct: Boolean,
    @SerialName("attempts_left") val attemptsLeft: Int, // 0: over, `pieces` gives the solution
    val pieces: List<JsonArray> = emptyList(),
    /** Writing: whether each word of the answer is at its place. */
    val placed: List<Boolean> = emptyList(),
    val transcript: String? = null,
) {
    /** Expected text in pieces: found in the answer or not, null for punctuation. */
    fun piecePairs(): List<Pair<String, Boolean?>> = pieces.map { it[0].jsonPrimitive.content to it[1].jsonPrimitive.booleanOrNull }
}

@Serializable
data class CalendarDay(
    val day: String,
    val due: Int,
    val streak: Int, // days in a row reached that day; 0 = no part finished
    val complete: Boolean, // every part finished
)

/** Whole weeks, from a Monday; `back` pages before the one of today. */
@Serializable
data class Calendar(
    val today: String,
    val days: List<CalendarDay>,
    val back: Int,
    @SerialName("has_previous") val hasPrevious: Boolean,
    val streak: Int,
)

@Serializable
data class Planning(
    /** Empty until the texts of the program are chosen. */
    val training: List<Step> = emptyList(),
    val counts: Map<String, Int>,
)

/** States of the most frequent words (top of the vocabulary). */
@Serializable
data class Coverage(
    val total: Int,
    val seen: Int,
    @SerialName("to_learn") val toLearn: Int,
    val learning: Int,
    val known: Int,
)

@Serializable
data class TokenResponse(@SerialName("access_token") val accessToken: String)
