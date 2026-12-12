package com.aurelia.manual.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** "Graphite & Copper" tokens from the Figma file (variables Manual / Color; Day values from their descriptions). */
@Immutable
data class ManualColors(
    val bg: Color, val surface: Color, val surfaceHigh: Color, val onBg: Color, val onBgMuted: Color,
    val accent: Color, val onAccent: Color, val success: Color, val outline: Color, val danger: Color,
)

val NightColors = ManualColors(
    bg = Color(0xFF0E0F12), surface = Color(0xFF1A1C21), surfaceHigh = Color(0xFF24272E), onBg = Color(0xFFF2EFEA),
    onBgMuted = Color(0xFFA4A6AD), accent = Color(0xFFC98B5A), onAccent = Color(0xFF16171A), success = Color(0xFF6FBF8E),
    outline = Color(0xFF33363E), danger = Color(0xFFB5483F),
)
val DayColors = ManualColors(
    bg = Color(0xFFF4F2EE), surface = Color(0xFFFFFFFF), surfaceHigh = Color(0xFFECE8E1), onBg = Color(0xFF16171A),
    onBgMuted = Color(0xFF5D6068), accent = Color(0xFFA8683A), onAccent = Color(0xFFFFFFFF), success = Color(0xFF2E8B57),
    outline = Color(0xFFD6D1C8), danger = Color(0xFFB5483F),
)

/** Text styles Manual/{Display…Caption} from Figma (Inter in Figma; the platform sans here). */
object ManualType {
    val display = TextStyle(fontSize = 34.sp, lineHeight = 40.sp, fontWeight = FontWeight.SemiBold)
    val title = TextStyle(fontSize = 28.sp, lineHeight = 34.sp, fontWeight = FontWeight.SemiBold)
    val headline = TextStyle(fontSize = 22.sp, lineHeight = 28.sp, fontWeight = FontWeight.Medium)
    val body = TextStyle(fontSize = 18.sp, lineHeight = 26.sp)
    val label = TextStyle(fontSize = 16.sp, lineHeight = 20.sp, fontWeight = FontWeight.Medium)
    val caption = TextStyle(fontSize = 14.sp, lineHeight = 18.sp)
}

object ManualDimens {
    val touch = 64.dp
    val rail = 96.dp
    val cardRadius = 20.dp
    val pillRadius = 32.dp
    val gutter = 24.dp
}

private val LocalManualColors = staticCompositionLocalOf { NightColors }

object Manual {
    val colors: ManualColors @Composable @ReadOnlyComposable get() = LocalManualColors.current
}

@Composable
fun ManualTheme(darkTheme: Boolean = true, content: @Composable () -> Unit) {
    val c = if (darkTheme) NightColors else DayColors
    val scheme = if (darkTheme) {
        darkColorScheme(primary = c.accent, onPrimary = c.onAccent, background = c.bg, onBackground = c.onBg,
            surface = c.surface, onSurface = c.onBg, surfaceVariant = c.surfaceHigh, onSurfaceVariant = c.onBgMuted, outline = c.outline)
    } else {
        lightColorScheme(primary = c.accent, onPrimary = c.onAccent, background = c.bg, onBackground = c.onBg,
            surface = c.surface, onSurface = c.onBg, surfaceVariant = c.surfaceHigh, onSurfaceVariant = c.onBgMuted, outline = c.outline)
    }
    CompositionLocalProvider(LocalManualColors provides c) {
        MaterialTheme(
            colorScheme = scheme,
            typography = Typography(bodyLarge = ManualType.body, labelLarge = ManualType.label, titleLarge = ManualType.title),
            content = content,
        )
    }
}
