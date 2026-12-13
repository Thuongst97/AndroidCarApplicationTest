package com.aurelia.manual.ui.screens

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Stop
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.aurelia.manual.domain.MassageProgram
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.components.ManualButton
import com.aurelia.manual.ui.components.ManualChip
import com.aurelia.manual.ui.components.ScreenHeader
import com.aurelia.manual.ui.theme.Manual
import com.aurelia.manual.ui.theme.ManualDimens
import com.aurelia.manual.ui.theme.ManualType
import kotlinx.coroutines.delay
import kotlin.math.roundToInt

/** Goal chip shared by the simulators. */
@Composable
private fun GoalChip(text: String, reached: Boolean) {
    val c = Manual.colors
    Row(
        Modifier.clip(RoundedCornerShape(20.dp)).background(c.surfaceHigh).testTag(TestTags.SIM_GOAL).padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Outlined.Check, null, tint = if (reached) c.success else c.accent, modifier = Modifier.size(18.dp))
        Spacer(Modifier.width(8.dp))
        Text("Goal: $text", style = ManualType.caption, color = c.onBg)
    }
}

// ---- Sunroof ------------------------------------------------------------------------------------

/** Sunroof simulator (Figma 04/04b): swipe down on the pad opens (100 %), swipe up closes (0 %). */
@Composable
fun SunroofSimulator(onBack: () -> Unit, modifier: Modifier = Modifier) {
    val c = Manual.colors
    var open by rememberSaveable { mutableIntStateOf(0) }
    var drag by remember { mutableFloatStateOf(0f) }
    val shown by animateFloatAsState(open / 100f, label = "roof")

    Column(modifier.fillMaxSize().testTag(TestTags.SIM_SUNROOF).padding(horizontal = 24.dp, vertical = 14.dp)) {
        ScreenHeader("Panoramic sunroof", "Simulator · practise before you drive", onBack)
        Spacer(Modifier.height(8.dp))
        GoalChip("open the sunroof fully", reached = open == 100)
        Spacer(Modifier.height(10.dp))
        Row(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            Column(Modifier.weight(1f).fillMaxHeight()) {
                Box(
                    Modifier.weight(1f).fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(c.surface).padding(16.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    // Roof outline with the glass opening growing from the top.
                    Box(Modifier.fillMaxHeight().width(120.dp).clip(RoundedCornerShape(48.dp)).background(c.surfaceHigh)) {
                        Box(
                            Modifier.align(Alignment.TopCenter).padding(top = 16.dp).width(80.dp).fillMaxHeight(0.15f + 0.6f * shown)
                                .clip(RoundedCornerShape(16.dp))
                                .background(Brush.verticalGradient(listOf(Color(0xFF3B4E78), Color(0xFF9DB4D6)))),
                        )
                    }
                }
                Spacer(Modifier.height(6.dp))
                Text(
                    if (open == 100) "Sunroof open · 100%" else "Sunroof closed · 0%",
                    style = ManualType.headline,
                    color = if (open == 100) c.success else c.onBg,
                    modifier = Modifier.testTag(TestTags.SUNROOF_STATUS),
                )
            }
            Box(
                Modifier
                    .weight(1f)
                    .fillMaxHeight()
                    .clip(RoundedCornerShape(20.dp))
                    .background(c.surface)
                    .border(2.dp, if (open == 100) c.success else c.outline, RoundedCornerShape(20.dp))
                    .draggable(
                        rememberDraggableState { drag += it },
                        Orientation.Vertical,
                        onDragStarted = { drag = 0f },
                        onDragStopped = {
                            if (drag > 40f) open = 100 else if (drag < -40f) open = 0
                            drag = 0f
                        },
                    )
                    .semantics { contentDescription = "Roof touch pad: swipe down to open, up to close" }
                    .testTag(TestTags.SUNROOF_PAD)
                    .padding(16.dp),
                contentAlignment = Alignment.Center,
            ) {
                if (open == 100) {
                    Row(
                        Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(c.surfaceHigh).testTag(TestTags.SIM_SUCCESS).padding(16.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(Icons.Outlined.Check, null, tint = c.success, modifier = Modifier.size(32.dp))
                        Spacer(Modifier.width(14.dp))
                        Column {
                            Text("Goal reached", style = ManualType.headline, color = c.success)
                            Text("You opened the sunroof fully. In the car, the same swipe works on the roof console.",
                                style = ManualType.caption, color = c.onBg)
                        }
                    }
                    Text("Swipe up to close", style = ManualType.caption, color = c.onBgMuted, modifier = Modifier.align(Alignment.BottomCenter))
                } else {
                    Text("Swipe down here to open", style = ManualType.body, color = c.onBgMuted)
                }
            }
        }
    }
}

// ---- Ambient light ------------------------------------------------------------------------------

private val HueStops = listOf(
    Color(0xFFE0703A), Color(0xFFE8B23A), Color(0xFFB8E03A), Color(0xFF3AE0A0),
    Color(0xFF3AA8E0), Color(0xFF8A5AE0), Color(0xFFE05A9C),
)

/** Colour name for a hue position 0..1 on the bar. */
internal fun hueName(hue: Float): String = when {
    hue < 0.12f -> "Copper"
    hue < 0.22f -> "Amber"
    hue < 0.38f -> "Lime"
    hue < 0.55f -> "Mint"
    hue < 0.70f -> "Ice blue"
    hue < 0.85f -> "Violet"
    else -> "Rose"
}

internal fun hueColor(hue: Float): Color {
    val x = hue.coerceIn(0f, 1f) * (HueStops.size - 1)
    val i = x.toInt().coerceAtMost(HueStops.size - 2)
    return lerp(HueStops[i], HueStops[i + 1], x - i)
}

/** Ambient light simulator (Figma 05): hue and brightness sliders, value text "Copper · 70%". */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AmbientSimulator(onBack: () -> Unit, modifier: Modifier = Modifier) {
    val c = Manual.colors
    var hue by rememberSaveable { mutableFloatStateOf(0.06f) }
    var brightness by rememberSaveable { mutableFloatStateOf(0.7f) }
    val name = hueName(hue)
    val percent = (brightness * 100).roundToInt()

    Column(modifier.fillMaxSize().testTag(TestTags.SIM_AMBIENT).padding(horizontal = 24.dp, vertical = 14.dp)) {
        ScreenHeader("Ambient light", "Simulator · drag the sliders", onBack, trailing = {
            Text("$name · $percent%", style = ManualType.headline, color = c.accent, modifier = Modifier.testTag(TestTags.AMBIENT_VALUE))
        })
        Spacer(Modifier.height(8.dp))
        Box(
            Modifier.fillMaxWidth().height(96.dp).clip(RoundedCornerShape(20.dp)).background(c.surface)
                .testTag(TestTags.AMBIENT_PREVIEW).padding(horizontal = 20.dp, vertical = 12.dp),
        ) {
            Text("Cabin preview", style = ManualType.caption, color = c.onBgMuted)
            Box(
                Modifier.align(Alignment.Center).padding(top = 4.dp).fillMaxWidth().height(8.dp).clip(RoundedCornerShape(4.dp))
                    .background(hueColor(hue).copy(alpha = 0.25f + 0.75f * brightness)),
            )
        }
        Spacer(Modifier.height(4.dp))
        LabeledRow("Colour", name)
        Box(Modifier.fillMaxWidth().heightIn(min = 48.dp), contentAlignment = Alignment.Center) {
            Box(Modifier.fillMaxWidth().padding(horizontal = 10.dp).height(12.dp).clip(RoundedCornerShape(6.dp)).background(Brush.horizontalGradient(HueStops)))
            Slider(
                value = hue,
                onValueChange = { hue = it },
                colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = Color.Transparent, inactiveTrackColor = Color.Transparent),
                thumb = { RoundThumb() },
                modifier = Modifier.fillMaxWidth().semantics { contentDescription = "Colour" }.testTag(TestTags.HUE_SLIDER),
            )
        }
        LabeledRow("Brightness", "$percent%")
        Slider(
            value = brightness,
            onValueChange = { brightness = it },
            colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = c.accent, inactiveTrackColor = c.outline),
            thumb = { RoundThumb() },
            track = {
                Box(Modifier.fillMaxWidth().height(10.dp).clip(RoundedCornerShape(5.dp))
                    .background(Brush.horizontalGradient(listOf(c.surfaceHigh, hueColor(hue)))))
            },
            modifier = Modifier.fillMaxWidth().semantics { contentDescription = "Brightness" }.testTag(TestTags.BRIGHTNESS_SLIDER),
        )
        Spacer(Modifier.weight(1f))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            listOf("Copper" to 0.06f, "Ice blue" to 0.62f, "Violet" to 0.78f).forEach { (label, h) ->
                ManualChip(label, selected = name == label, onClick = { hue = h })
            }
            ManualButton("Save mood", onClick = {}, primary = true)
        }
    }
}

@Composable
private fun RoundThumb() {
    Box(Modifier.size(30.dp).clip(RoundedCornerShape(15.dp)).background(Color.White).border(3.dp, Manual.colors.accent, RoundedCornerShape(15.dp)))
}

@Composable
private fun LabeledRow(label: String, value: String) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp)) {
        Text(label, style = ManualType.caption, color = Manual.colors.onBgMuted, modifier = Modifier.weight(1f))
        Text(value, style = ManualType.label, color = Manual.colors.onBg)
    }
}

// ---- Massage ------------------------------------------------------------------------------------

private const val MASSAGE_SECONDS = 8 * 60

/** Massage simulator (Figma 06): program list, intensity 1-3, Start/Stop with an 8-minute countdown. */
@Composable
fun MassageSimulator(programs: List<MassageProgram>, onBack: () -> Unit, modifier: Modifier = Modifier) {
    val c = Manual.colors
    var program by rememberSaveable { mutableStateOf(programs.firstOrNull()?.id) }
    var intensity by rememberSaveable { mutableIntStateOf(2) }
    var running by rememberSaveable { mutableStateOf(false) }
    var remaining by rememberSaveable { mutableIntStateOf(MASSAGE_SECONDS) }

    LaunchedEffect(running) {
        while (running && remaining > 0) {
            delay(1_000)
            remaining--
        }
        if (remaining == 0) running = false
    }

    Column(modifier.fillMaxSize().testTag(TestTags.SIM_MASSAGE).padding(horizontal = 24.dp, vertical = 14.dp)) {
        ScreenHeader("Massage seats", "Simulator · choose and start", onBack)
        Spacer(Modifier.height(8.dp))
        GoalChip("start a massage at intensity 3", reached = running && intensity == 3)
        Spacer(Modifier.height(10.dp))
        Row(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            LazyColumn(
                Modifier.weight(1f).fillMaxHeight().testTag(TestTags.PROGRAM_LIST),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                contentPadding = PaddingValues(bottom = 8.dp),
            ) {
                items(programs, key = { it.id }) { p ->
                    val selected = p.id == program
                    val shape = RoundedCornerShape(16.dp)
                    Column(
                        Modifier.fillMaxWidth().heightIn(min = ManualDimens.touch).clip(shape)
                            .background(if (selected) c.accent.copy(alpha = 0.18f) else c.surface)
                            .border(1.dp, if (selected) c.accent else c.outline, shape)
                            .selectable(selected = selected, role = Role.RadioButton) { program = p.id }
                            .testTag(TestTags.program(p.id))
                            .padding(horizontal = 16.dp, vertical = 10.dp),
                    ) {
                        Text(p.name, style = ManualType.label, color = if (selected) c.accent else c.onBg)
                        Text(p.description, style = ManualType.caption, color = c.onBgMuted, maxLines = 1)
                    }
                }
            }
            Column(Modifier.weight(1f).fillMaxHeight(), horizontalAlignment = Alignment.CenterHorizontally) {
                Text("Intensity", style = ManualType.caption, color = c.onBgMuted)
                Spacer(Modifier.height(6.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    (1..3).forEach { level ->
                        ManualChip("$level", selected = level == intensity, onClick = { intensity = level },
                            modifier = Modifier.testTag(TestTags.intensity(level)))
                    }
                }
                Spacer(Modifier.weight(1f))
                Text(
                    "%02d:%02d".format(remaining / 60, remaining % 60),
                    style = ManualType.display,
                    color = if (running) c.accent else c.onBg,
                    modifier = Modifier.testTag(TestTags.MASSAGE_TIMER),
                )
                Spacer(Modifier.weight(1f))
                ManualButton(
                    if (running) "Stop" else "Start",
                    onClick = {
                        if (running) { running = false; remaining = MASSAGE_SECONDS } else running = true
                    },
                    primary = true,
                    icon = if (running) Icons.Outlined.Stop else Icons.Outlined.PlayArrow,
                    modifier = Modifier.fillMaxWidth().testTag(TestTags.MASSAGE_TOGGLE),
                )
            }
        }
    }
}
