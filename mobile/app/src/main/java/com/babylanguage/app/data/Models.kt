// Shapes returned by the FastAPI JSON API (src/babylanguage/api/schemas.py).

package com.babylanguage.app.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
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
)

@Serializable
data class Extraction(
    val id: Int,
    @SerialName("source_type") val sourceType: String, // text | youtube | video
    val title: String, // displayed title: custom one, otherwise the first words of the text
    @SerialName("custom_title") val customTitle: String? = null,
    val status: String, // pending | processing | done | failed
    val error: String? = null,
    @SerialName("word_count") val wordCount: Int = 0,
) {
    val inProgress: Boolean get() = status == "pending" || status == "processing"
}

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
) {
    val inProgress: Boolean get() = status == "pending" || status == "processing"

    fun segmentPairs(): List<Pair<String, Int?>> = segments.orEmpty().map { item ->
        val id = item.getOrNull(1)?.takeIf { it !is JsonNull }?.jsonPrimitive?.intOrNull
        item[0].jsonPrimitive.content to id
    }
}

@Serializable
data class StudyCard(@SerialName("item_id") val itemId: Int, val word: Word, val kind: String)

@Serializable
data class Study(val day: String, val done: Int, val total: Int, val card: StudyCard? = null)

@Serializable
data class AgendaDay(val day: String, val due: Int)

@Serializable
data class PlanningSummary(val profiles: Int, val known: Int, val learning: Int, val encountered: Int)

@Serializable
data class Planning(
    val today: Study,
    val counts: Map<String, Int>,
    val agenda: List<AgendaDay>,
    val summary: PlanningSummary,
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
