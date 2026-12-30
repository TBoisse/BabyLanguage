// Small shared UI pieces.

package com.babylanguage.app.ui.components

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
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
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button as MaterialButton
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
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
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.babylanguage.app.R
import com.babylanguage.app.ui.Palette
import kotlin.math.max
import okio.source

val Shape8 = RoundedCornerShape(8.dp)
val Shape12 = RoundedCornerShape(12.dp)

/** `loading`: dots instead of the label, this many of them green. */
@Composable
fun Button(
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    ghost: Boolean = false,
    danger: Boolean = false,
    enabled: Boolean = true,
    loading: Int? = null,
) {
    val color = if (danger) Palette.strongRed else Palette.accent
    val padding = PaddingValues(horizontal = 12.dp, vertical = 12.dp)
    val faded = modifier.alpha(if (enabled) 1f else 0.4f)
    val content: @Composable () -> Unit = {
        if (loading == null) {
            Text(label, fontWeight = FontWeight.Medium, fontSize = 15.sp)
        } else {
            // The label stays, invisible, so that the button keeps its size.
            Box(Modifier.clearAndSetSemantics { contentDescription = "Chargement" }, contentAlignment = Alignment.Center) {
                Text(label, fontWeight = FontWeight.Medium, fontSize = 15.sp, modifier = Modifier.alpha(0f))
                LoadingDots(loading)
            }
        }
    }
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
                containerColor = color,
                contentColor = Palette.primary,
                disabledContainerColor = color,
                disabledContentColor = Palette.primary,
            ),
        ) { content() }
    }
}

/** Number of dots of a loading button. */
const val LOADING_DOTS = 3

@Composable
private fun LoadingDots(green: Int) {
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        repeat(LOADING_DOTS) { i ->
            val color by animateColorAsState(if (i < green) Palette.accent else Palette.faint, tween(150), label = "dot")
            Box(Modifier.size(8.dp).background(color, CircleShape))
        }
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

/** Number of words in a state. */
@Composable
fun StateCount(color: Color, text: String) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Box(Modifier.size(8.dp).background(color, CircleShape))
        Text(text, color = Palette.muted, fontSize = 14.sp)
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

/** Asked before anything is lost, and before signing out: each button says what it does. */
class Confirmation(
    val question: String,
    val consequence: String?,
    val confirm: String,
    val keep: String,
    val danger: Boolean = true,
    val onConfirm: () -> Unit,
)

@Composable
fun ConfirmDialog(asked: Confirmation?, onClose: () -> Unit) {
    if (asked == null) return
    Dialog(onClose, DialogProperties(usePlatformDefaultWidth = false)) {
        Column(
            Modifier
                .padding(16.dp)
                .widthIn(max = 448.dp)
                .fillMaxWidth()
                .background(Palette.surface, Shape12)
                .border(1.dp, Palette.line, Shape12)
                .padding(24.dp),
        ) {
            Text(asked.question, color = Palette.text, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
            asked.consequence?.let { Text(it, color = Palette.muted, fontSize = 14.sp, modifier = Modifier.padding(top = 8.dp)) }
            Column(Modifier.padding(top = 24.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(asked.keep, onClose, Modifier.fillMaxWidth(), ghost = true)
                Button(
                    asked.confirm,
                    {
                        onClose()
                        asked.onConfirm()
                    },
                    Modifier.fillMaxWidth(),
                    danger = asked.danger,
                )
            }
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
            .background(Palette.surface, Shape12)
            .border(1.dp, Palette.line, Shape12)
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

/** "Espagnol → Français", the second language greyed. The arrow is an icon: the one of the font is not
 *  centered on the text. */
@Composable
fun LanguagePair(source: String, target: String, modifier: Modifier = Modifier, fontWeight: FontWeight? = null) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(source, color = Palette.text, fontWeight = fontWeight)
        LineIcon(AppIcon.Forward, Palette.faint, 16.dp, "vers")
        Text(target, color = Palette.faint, fontWeight = fontWeight)
    }
}

@Composable
fun Arrow(icon: AppIcon, label: String, enabled: Boolean = true, color: Color = Palette.muted, onClick: () -> Unit) {
    Box(
        Modifier
            .size(44.dp)
            .alpha(if (enabled) 1f else 0.3f)
            .clip(Shape8)
            .clickable(enabled, role = Role.Button, onClick = onClick)
            .semantics { contentDescription = label },
        contentAlignment = Alignment.Center,
    ) { LineIcon(icon, color, 20.dp) }
}

/** Top of a part of the training: way back, name, progress of the day. */
@Composable
fun PartHeader(label: String, done: Int, total: Int, onBack: () -> Unit) {
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.offset(x = (-12).dp)) { Arrow(AppIcon.Back, "Tous les entraînements", color = Palette.accent, onClick = onBack) }
            Text(label, color = Palette.muted, fontSize = 14.sp, modifier = Modifier.weight(1f).offset(x = (-8).dp))
            if (total > 0) Text("$done / $total", color = Palette.muted, fontSize = 14.sp)
        }
        ProgressLine(done.toFloat() / maxOf(1, total), Modifier.padding(top = 4.dp))
    }
}

/** Drawing only: what it belongs to is the touch target. */
@Composable
fun Switch(checked: Boolean, color: Color = Palette.accent, width: Dp = 36.dp, height: Dp = 20.dp, margin: Dp = 2.dp) {
    Box(
        Modifier.size(width, height).background(if (checked) color else Palette.off, CircleShape).padding(margin),
        contentAlignment = if (checked) Alignment.CenterEnd else Alignment.CenterStart,
    ) {
        Box(Modifier.size(16.dp).background(Palette.text, CircleShape))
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
        Switch(checked, color)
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
