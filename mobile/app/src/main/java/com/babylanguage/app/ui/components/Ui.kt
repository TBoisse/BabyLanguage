// Small shared UI pieces.

package com.babylanguage.app.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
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
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.babylanguage.app.R
import com.babylanguage.app.ui.Palette
import kotlinx.coroutines.delay
import androidx.compose.material3.Button as MaterialButton

val Shape8 = RoundedCornerShape(8.dp)

@Composable
fun Button(label: String, onClick: () -> Unit, modifier: Modifier = Modifier, ghost: Boolean = false, enabled: Boolean = true) {
    val padding = PaddingValues(horizontal = 12.dp, vertical = 12.dp)
    val faded = modifier.alpha(if (enabled) 1f else 0.4f)
    val content: @Composable () -> Unit = { Text(label, fontWeight = FontWeight.Medium, fontSize = 15.sp) }
    if (ghost) {
        OutlinedButton(
            onClick, faded, enabled, shape = Shape8, contentPadding = padding,
            border = BorderStroke(1.dp, Palette.line),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = Palette.text, disabledContentColor = Palette.text),
        ) { content() }
    } else {
        MaterialButton(
            onClick, faded, enabled, shape = Shape8, contentPadding = padding,
            colors = ButtonDefaults.buttonColors(
                containerColor = Palette.accent,
                contentColor = Palette.primary,
                disabledContainerColor = Palette.accent,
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
    minLines: Int = 1,
    maxLines: Int = if (singleLine) 1 else Int.MAX_VALUE, // beyond: the field scrolls
    leadingIcon: AppIcon? = null,
    onDone: (() -> Unit)? = null, // key of the keyboard, which is then closed
) {
    val interaction = remember { MutableInteractionSource() }
    val focused by interaction.collectIsFocusedAsState()
    BasicTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = modifier.fillMaxWidth(),
        singleLine = singleLine,
        minLines = minLines,
        maxLines = maxLines,
        textStyle = FIELD_STYLE,
        cursorBrush = SolidColor(Palette.accent),
        visualTransformation = if (password) PasswordVisualTransformation() else VisualTransformation.None,
        keyboardOptions = keyboardOptions,
        keyboardActions = KeyboardActions {
            onDone?.invoke()
            defaultKeyboardAction(if (onDone != null) ImeAction.Done else keyboardOptions.imeAction)
        },
        interactionSource = interaction,
        decorationBox = { inner ->
            Row(
                Modifier
                    .background(Palette.surface, Shape8)
                    .border(1.dp, if (focused) Palette.accent else Palette.line, Shape8)
                    .padding(start = if (leadingIcon != null) 8.dp else 12.dp, end = 12.dp, top = 10.dp, bottom = 10.dp),
                verticalAlignment = if (singleLine) Alignment.CenterVertically else Alignment.Top,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                leadingIcon?.let { LineIcon(it, Palette.faint, 16.dp) }
                Box(Modifier.weight(1f)) {
                    if (value.isEmpty()) Text(placeholder, style = FIELD_STYLE, color = Palette.faint)
                    inner()
                }
            }
        },
    )
}

private val FIELD_STYLE = TextStyle(color = Palette.text, fontSize = 16.sp, lineHeight = 24.sp)

/** Field opening a list of choices. */
@Composable
fun <T> Select(options: List<T>, selected: T, label: (T) -> String, onSelect: (T) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        Row(
            Modifier
                .fillMaxWidth()
                .clip(Shape8)
                .background(Palette.surface)
                .border(1.dp, if (open) Palette.accent else Palette.line, Shape8)
                .clickable(role = Role.DropdownList) { open = true }
                .padding(horizontal = 12.dp, vertical = 10.dp),
        ) {
            Text(label(selected), style = FIELD_STYLE, modifier = Modifier.weight(1f))
            Text("▾", style = FIELD_STYLE, color = Palette.muted)
        }
        DropdownMenu(open, { open = false }, containerColor = Palette.surface, border = BorderStroke(1.dp, Palette.line)) {
            options.forEach { option ->
                DropdownMenuItem(
                    { Text(label(option), color = if (option == selected) Palette.accent else Palette.text) },
                    onClick = {
                        open = false
                        onSelect(option)
                    },
                )
            }
        }
    }
}

/** Box only: the row it belongs to is the touch target. */
@Composable
fun Check(checked: Boolean, enabled: Boolean = true) {
    Checkbox(
        checked,
        null,
        enabled = enabled,
        colors = CheckboxDefaults.colors(checkedColor = Palette.accent, checkmarkColor = Palette.primary, uncheckedColor = Palette.faint),
    )
}

/** Deletion in two steps, without a dialog: the state goes back to false after 4 seconds. */
@Composable
fun rememberConfirm() = remember { mutableStateOf(false) }.also { armed ->
    LaunchedEffect(armed.value) {
        if (armed.value) {
            delay(4000)
            armed.value = false
        }
    }
}

/** Large title of a page. */
@Composable
fun PageTitle(text: String) {
    Text(text, color = Palette.text, fontSize = 36.sp, lineHeight = 36.sp, letterSpacing = (-0.9).sp, fontWeight = FontWeight.ExtraBold)
}

/** Top of every page; it scrolls with it. */
@Composable
fun Logo() {
    Box(Modifier.fillMaxWidth().padding(top = 12.dp, bottom = 16.dp), contentAlignment = Alignment.Center) {
        Image(painterResource(R.drawable.logo), contentDescription = null, Modifier.size(40.dp))
    }
}

/** Page whose content is not there yet. */
@Composable
fun PageLoading(error: String?) {
    Column {
        Logo()
        if (error != null) ErrorText(error) else Loading()
    }
}

@Composable
fun Chip(label: String, active: Boolean, onClick: () -> Unit) {
    Text(
        label,
        color = if (active) Palette.accent else Palette.muted,
        fontSize = 14.sp,
        modifier = Modifier
            .border(1.dp, if (active) Palette.accent else Palette.line, Shape8)
            .clip(Shape8)
            .selectable(active, role = Role.RadioButton, onClick = onClick)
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
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                "←",
                color = Palette.faint,
                fontSize = 16.sp,
                modifier = Modifier.clickable(onClickLabel = "Retour", onClick = onBack).padding(top = 8.dp, bottom = 8.dp, end = 16.dp),
            )
            Text(label, color = Palette.muted, fontSize = 14.sp, modifier = Modifier.weight(1f))
            if (total > 0) Text("$done / $total", color = Palette.muted, fontSize = 14.sp)
        }
        ProgressLine(done.toFloat() / maxOf(1, total), Modifier.padding(top = 4.dp))
    }
}

/** Switch; its label is part of the touch target. */
@Composable
fun Toggle(label: String, checked: Boolean, modifier: Modifier = Modifier, color: Color = Palette.accent, onChange: (Boolean) -> Unit) {
    Row(
        modifier.toggleable(checked, role = Role.Switch, onValueChange = onChange).padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        val track = if (checked) color else Palette.off
        Box(Modifier.size(36.dp, 20.dp).background(track, CircleShape).padding(2.dp), contentAlignment = if (checked) Alignment.CenterEnd else Alignment.CenterStart) {
            Box(Modifier.size(16.dp).background(Palette.text, CircleShape))
        }
        Text(label, color = Palette.muted, fontSize = 14.sp)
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
    Text(text, color = Palette.faint, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(vertical = 32.dp))
}

@Composable
fun ErrorText(text: String?) {
    if (text != null) Text(text, color = Palette.red, fontSize = 14.sp, modifier = Modifier.padding(top = 8.dp))
}

@Composable
fun Label(text: String) {
    Text(text, color = Palette.muted, fontSize = 14.sp)
}

/** Shown by every tab until the account has a profile. */
@Composable
fun NoProfile(onCreate: () -> Unit) {
    Column {
        Logo()
        Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterVertically)) {
            Empty("Aucun profil.")
            Button("Créer un profil", onCreate, Modifier.fillMaxWidth())
        }
    }
}
