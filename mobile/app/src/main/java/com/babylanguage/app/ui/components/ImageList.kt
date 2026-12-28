// Images chosen for an extraction, in reading order.

package com.babylanguage.app.ui.components

import android.graphics.Bitmap
import android.net.Uri
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.data.Images
import com.babylanguage.app.ui.Palette

@Composable
fun ImageList(images: List<Uri>, enabled: Boolean, onChange: (List<Uri>) -> Unit) {
    fun move(from: Int, to: Int) = onChange(images.toMutableList().apply { add(to, removeAt(from)) })
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        images.forEachIndexed { i, uri ->
            key(uri) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("${i + 1}", color = Palette.faint, fontSize = 14.sp, textAlign = TextAlign.End, modifier = Modifier.width(20.dp))
                    Spacer(Modifier.width(12.dp))
                    Thumbnail(uri)
                    Spacer(Modifier.weight(1f))
                    Action("↑", "Monter", enabled && i > 0) { move(i, i - 1) }
                    Action("↓", "Descendre", enabled && i < images.lastIndex) { move(i, i + 1) }
                    Action("×", "Retirer", enabled) { onChange(images - uri) }
                }
            }
        }
    }
}

@Composable
private fun Action(symbol: String, label: String, enabled: Boolean, onClick: () -> Unit) {
    Box(
        Modifier
            .size(44.dp)
            .alpha(if (enabled) 1f else 0.3f)
            .clip(Shape8)
            .clickable(enabled, onClick = onClick)
            .semantics { contentDescription = label },
        contentAlignment = Alignment.Center,
    ) { Text(symbol, color = Palette.muted, fontSize = 20.sp) }
}

@Composable
private fun Thumbnail(uri: Uri) {
    val resolver = LocalContext.current.contentResolver
    val bitmap by produceState<Bitmap?>(null, uri) { value = Images.thumbnail(resolver, uri, 256) }
    Box(Modifier.size(56.dp).clip(Shape8).background(Palette.surface)) {
        bitmap?.let { Image(it.asImageBitmap(), contentDescription = null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop) }
    }
}
