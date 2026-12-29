// Images of an extraction: photos taken with the camera app, thumbnails, upload.

package com.babylanguage.app.data

import android.content.ContentResolver
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Build
import android.provider.OpenableColumns
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.util.UUID
import kotlin.math.max

private const val DAY_MS = 24 * 60 * 60 * 1000L
private val SENT_AS_IS = setOf("image/jpeg", "image/png", "image/webp")

object Images {
    /** Where the camera app writes the next photo. Photos of previous days are deleted. */
    fun newPhoto(context: Context): Uri {
        val directory = File(context.cacheDir, "photos").apply { mkdirs() }
        directory.listFiles()?.filter { it.lastModified() < System.currentTimeMillis() - DAY_MS }?.forEach { it.delete() }
        val file = File(directory, "photo-${UUID.randomUUID()}.jpg")
        return FileProvider.getUriForFile(context, "${context.packageName}.files", file)
    }

    /** Null when the image cannot be read. */
    suspend fun thumbnail(resolver: ContentResolver, uri: Uri, side: Int): Bitmap? = withContext(Dispatchers.IO) {
        try {
            decode(resolver, uri, side)
        } catch (_: Exception) {
            null
        }
    }

    /** Images the server does not read (HEIC of some phones) are converted to JPEG. */
    suspend fun filePart(resolver: ContentResolver, uri: Uri, name: String, size: Long?): Api.FilePart {
        val type = resolver.getType(uri)
        if (type in SENT_AS_IS) return Api.FilePart(name, Api.uriBody(resolver, uri, type?.toMediaTypeOrNull(), size))
        val jpeg = withContext(Dispatchers.IO) {
            val bitmap = try {
                decode(resolver, uri, 4000)
            } catch (_: Exception) {
                null
            } ?: throw ApiException(0, "Image illisible : $name")
            ByteArrayOutputStream().also { bitmap.compress(Bitmap.CompressFormat.JPEG, 92, it) }.toByteArray()
        }
        return Api.FilePart(name, jpeg.toRequestBody("image/jpeg".toMediaType()))
    }

    /** Upright image, reduced so that its longest side stays close to `side`. */
    private fun decode(resolver: ContentResolver, uri: Uri, side: Int): Bitmap? {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            return ImageDecoder.decodeBitmap(ImageDecoder.createSource(resolver, uri)) { decoder, info, _ ->
                decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                decoder.setTargetSampleSize(max(1, max(info.size.width, info.size.height) / side))
            }
        }
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        open(resolver, uri).use { BitmapFactory.decodeStream(it, null, bounds) }
        val options = BitmapFactory.Options().apply { inSampleSize = max(1, max(bounds.outWidth, bounds.outHeight) / side) }
        return open(resolver, uri).use { BitmapFactory.decodeStream(it, null, options) }
    }

    private fun open(resolver: ContentResolver, uri: Uri) = resolver.openInputStream(uri) ?: throw IOException("Fichier illisible")
}

/** Display name and size of a picked document (size null when the provider does not know it). */
fun fileInfo(resolver: ContentResolver, uri: Uri): Pair<String, Long?> {
    resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { cursor ->
        if (cursor.moveToFirst()) {
            val name = cursor.getString(0) ?: "fichier"
            val size = if (cursor.isNull(1)) null else cursor.getLong(1)
            return name to size
        }
    }
    return (uri.lastPathSegment ?: "fichier") to null
}
