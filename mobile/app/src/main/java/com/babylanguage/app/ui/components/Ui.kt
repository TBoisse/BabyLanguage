// Small shared UI pieces.

package com.babylanguage.app.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.ui.Palette
import androidx.compose.material3.Button as MaterialButton

val Shape8 = RoundedCornerShape(8.dp)

@Composable
fun Button(label: String, onClick: () -> Unit, modifier: Modifier = Modifier, ghost: Boolean = false, enabled: Boolean = true) {
    val padding = PaddingValues(horizontal = 16.dp, vertical = 12.dp)
    val content: @Composable () -> Unit = { Text(label, fontWeight = FontWeight.SemiBold, fontSize = 15.sp) }
    if (ghost) {
        OutlinedButton(
            onClick, modifier, enabled, shape = Shape8, contentPadding = padding,
            border = BorderStroke(1.dp, Palette.line),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = Palette.text),
        ) { content() }
    } else {
        MaterialButton(
            onClick, modifier, enabled, shape = Shape8, contentPadding = padding,
            colors = ButtonDefaults.buttonColors(
                containerColor = Palette.accent,
                contentColor = Palette.primary,
                disabledContainerColor = Palette.accent.copy(alpha = 0.4f),
                disabledContentColor = Palette.primary,
            ),
        ) { content() }
    }
}

@Composable
fun Input(
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    modifier: Modifier = Modifier,
    singleLine: Boolean = true,
    password: Boolean = false,
    keyboardOptions: KeyboardOptions = KeyboardOptions.Default,
    leadingIcon: (@Composable () -> Unit)? = null,
    minLines: Int = 1,
    maxLines: Int = if (singleLine) 1 else Int.MAX_VALUE, // beyond: the field scrolls
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = modifier.fillMaxWidth(),
        placeholder = { Text(placeholder, color = Palette.faint) },
        singleLine = singleLine,
        minLines = minLines,
        maxLines = maxLines,
        visualTransformation = if (password) PasswordVisualTransformation() else VisualTransformation.None,
        keyboardOptions = keyboardOptions,
        leadingIcon = leadingIcon,
        shape = Shape8,
        colors = OutlinedTextFieldDefaults.colors(
            focusedContainerColor = Palette.surface,
            unfocusedContainerColor = Palette.surface,
            focusedBorderColor = Palette.accent,
            unfocusedBorderColor = Palette.line,
            focusedTextColor = Palette.text,
            unfocusedTextColor = Palette.text,
            cursorColor = Palette.accent,
        ),
    )
}

@Composable
fun Chip(label: String, active: Boolean, onClick: () -> Unit) {
    Text(
        label,
        color = if (active) Palette.accent else Palette.muted,
        modifier = Modifier
            .border(1.dp, if (active) Palette.accent else Palette.line, Shape8)
            .clip(Shape8)
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 8.dp),
    )
}

@Composable
fun Card(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier
            .fillMaxWidth()
            .background(Palette.surface, RoundedCornerShape(12.dp))
            .border(1.dp, Palette.line, RoundedCornerShape(12.dp))
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        content = content,
    )
}

@Composable
fun ProgressLine(fraction: Float, modifier: Modifier = Modifier) {
    Box(modifier.fillMaxWidth().height(4.dp).clip(RoundedCornerShape(2.dp)).background(Palette.line)) {
        Box(Modifier.fillMaxWidth(fraction.coerceIn(0f, 1f)).fillMaxHeight().background(Palette.accent))
    }
}

/** Top of a part of the training: way back, name, progress of the day. */
@Composable
fun PartHeader(label: String, done: Int, total: Int, onBack: () -> Unit) {
    Column(Modifier.padding(top = 4.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                "←",
                color = Palette.muted,
                fontSize = 20.sp,
                modifier = Modifier.clickable(onClickLabel = "Retour", onClick = onBack).padding(top = 8.dp, bottom = 8.dp, end = 16.dp),
            )
            Text(label, color = Palette.muted, fontSize = 14.sp, modifier = Modifier.weight(1f))
            if (total > 0) Text("$done / $total", color = Palette.muted, fontSize = 14.sp)
        }
        ProgressLine(done.toFloat() / maxOf(1, total), Modifier.padding(top = 4.dp))
    }
}

/** Switch; its label is part of the touch target. `spread`: label on the left, switch on the right of the row. */
@Composable
fun Toggle(label: String, checked: Boolean, modifier: Modifier = Modifier, color: Color = Palette.accent, spread: Boolean = false, onChange: (Boolean) -> Unit) {
    Row(
        modifier.toggleable(checked, role = Role.Switch, onValueChange = onChange).padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        if (spread) Text(label, color = Palette.text, modifier = Modifier.weight(1f))
        val track = if (checked) color else Palette.line
        Box(Modifier.size(36.dp, 20.dp).background(track, CircleShape).padding(2.dp), contentAlignment = if (checked) Alignment.CenterEnd else Alignment.CenterStart) {
            Box(Modifier.size(16.dp).background(Palette.text, CircleShape))
        }
        if (!spread) Text(label, color = Palette.muted, fontSize = 14.sp)
    }
}

@Composable
fun Loading(modifier: Modifier = Modifier) {
    Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        CircularProgressIndicator(color = Palette.accent)
    }
}

@Composable
fun Empty(text: String) {
    Text(text, color = Palette.faint, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(vertical = 40.dp))
}

@Composable
fun ErrorText(text: String?) {
    if (text != null) Text(text, color = Palette.red, modifier = Modifier.padding(top = 8.dp))
}

@Composable
fun Label(text: String) {
    Text(text, color = Palette.muted, fontSize = 13.sp)
}

/** Shown by every tab until the account has a profile. */
@Composable
fun NoProfile(onCreate: () -> Unit) {
    Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterVertically)) {
        Empty("Aucun profil.")
        Button("Créer un profil", onCreate, Modifier.fillMaxWidth())
    }
}
