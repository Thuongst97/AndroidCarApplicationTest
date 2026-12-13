package com.aurelia.manual.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.AirlineSeatReclineExtra
import androidx.compose.material.icons.outlined.Build
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material.icons.outlined.MusicNote
import androidx.compose.material.icons.outlined.Shield
import androidx.compose.material.icons.outlined.Speed
import androidx.compose.material.icons.outlined.WbSunny
import androidx.compose.material3.Icon
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.disabled
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.theme.Manual
import com.aurelia.manual.ui.theme.ManualDimens
import com.aurelia.manual.ui.theme.ManualType

/** Category / feature icon names used in the catalog → Material icons (the Figma Icon set). */
fun iconFor(name: String): ImageVector = when (name) {
    "assist" -> Icons.Outlined.Speed
    "comfort" -> Icons.Outlined.AirlineSeatReclineExtra
    "lighting" -> Icons.Outlined.Lightbulb
    "infotainment" -> Icons.Outlined.MusicNote
    "safety" -> Icons.Outlined.Shield
    "care" -> Icons.Outlined.Build
    "sunroof" -> Icons.Outlined.WbSunny
    else -> Icons.Outlined.Lightbulb
}

/**
 * Pill button (Figma "Button", Kind=Primary/Secondary), at least 64 dp high. When disabled it has
 * no click action at all, so rotary focus skips it and tests see it as not enabled.
 */
@Composable
fun ManualButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    primary: Boolean = false,
    enabled: Boolean = true,
    icon: ImageVector? = null,
) {
    val c = Manual.colors
    val bg = if (primary) c.accent else c.surfaceHigh
    val fg = if (primary) c.onAccent else c.onBg
    val shape = RoundedCornerShape(ManualDimens.pillRadius)
    Row(
        modifier
            .heightIn(min = ManualDimens.touch)
            .widthIn(min = ManualDimens.touch)
            .clip(shape)
            .background(if (enabled) bg else c.surface)
            .then(
                if (enabled) Modifier.clickable(role = Role.Button, onClick = onClick)
                else Modifier.semantics(mergeDescendants = true) { disabled() },
            )
            .padding(horizontal = 24.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Center,
    ) {
        val tint = if (enabled) fg else c.onBgMuted
        if (icon != null) {
            Icon(icon, contentDescription = null, tint = tint, modifier = Modifier.size(22.dp))
            Spacer(Modifier.width(8.dp))
        }
        Text(text, style = ManualType.label, color = tint)
    }
}

/** Round 64 dp icon button (Figma "IconButton"). [state] adds a stateDescription for toggles. */
@Composable
fun ManualIconButton(
    icon: ImageVector,
    description: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    state: String? = null,
    active: Boolean = false,
) {
    val c = Manual.colors
    Box(
        modifier
            .size(ManualDimens.touch)
            .clip(CircleShape)
            .background(c.surfaceHigh)
            .clickable(role = Role.Button, onClick = onClick)
            .semantics {
                contentDescription = description
                if (state != null) stateDescription = state
            },
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, contentDescription = null, tint = if (active) c.accent else c.onBg, modifier = Modifier.size(26.dp))
    }
}

/** Selectable pill chip (Figma "Chip"), 64 dp touch height. */
@Composable
fun ManualChip(text: String, selected: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val c = Manual.colors
    val shape = RoundedCornerShape(ManualDimens.pillRadius)
    Box(
        modifier
            .heightIn(min = ManualDimens.touch)
            .widthIn(min = ManualDimens.touch)
            .clip(shape)
            .background(if (selected) c.accent.copy(alpha = 0.18f) else c.surface)
            .border(1.dp, if (selected) c.accent else c.outline, shape)
            .selectable(selected = selected, role = Role.Tab, onClick = onClick)
            .padding(horizontal = 22.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, style = ManualType.label, color = if (selected) c.accent else c.onBg)
    }
}

/** Screen header: optional back button, title and subtitle, trailing actions. */
@Composable
fun ScreenHeader(
    title: String,
    subtitle: String?,
    onBack: (() -> Unit)?,
    modifier: Modifier = Modifier,
    titleModifier: Modifier = Modifier,
    trailing: @Composable () -> Unit = {},
) {
    val c = Manual.colors
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        if (onBack != null) {
            ManualIconButton(Icons.AutoMirrored.Outlined.ArrowBack, "Back", onBack, Modifier.testTag(TestTags.BACK))
            Spacer(Modifier.width(16.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(title, style = ManualType.title, color = c.onBg, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = titleModifier)
            if (subtitle != null) Text(subtitle, style = ManualType.caption, color = c.onBgMuted, maxLines = 1)
        }
        trailing()
    }
}


@Composable
fun ManualSnackbarHost(state: SnackbarHostState, modifier: Modifier = Modifier) {
    val c = Manual.colors
    SnackbarHost(state, modifier) { data ->
        Row(
            Modifier
                .padding(16.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(c.surfaceHigh)
                .testTag(TestTags.SNACKBAR)
                .padding(start = 20.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(data.visuals.message, style = ManualType.body, color = c.onBg)
            val action = data.visuals.actionLabel
            if (action != null) {
                Spacer(Modifier.width(16.dp))
                Box(
                    Modifier
                        .heightIn(min = ManualDimens.touch)
                        .widthIn(min = ManualDimens.touch)
                        .clickable(role = Role.Button) { data.performAction() }
                        .testTag(TestTags.SNACKBAR_UNDO)
                        .padding(horizontal = 16.dp),
                    contentAlignment = Alignment.Center,
                ) { Text(action, style = ManualType.label, color = c.accent) }
            } else {
                Spacer(Modifier.width(20.dp).heightIn(min = 56.dp))
            }
        }
    }
}
