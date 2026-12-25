package com.aurelia.manual.uimatch

import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.test.junit4.ComposeContentTestRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeDown
import com.aurelia.manual.domain.SimulatorKind
import com.aurelia.manual.ui.ManualApp
import com.aurelia.manual.ui.Navigator
import com.aurelia.manual.ui.Route
import com.aurelia.manual.ui.TestTags

/*
 * How each screen in ui-match/screens.yaml is shown for the comparison with Figma. The whole app is
 * rendered (with the rail), because the Figma frames show it. The catalog is fixed, the theme is
 * Night and the app shows no clock, so every capture is the same.
 */

@Composable
private fun App(vararg routes: Route) {
    val nav = remember { Navigator().apply { routes.forEach(::push) } }
    ManualApp(nav = nav)
}

@Composable
fun HomeDefault() = App()

@Composable
fun Sunroof() = App(Route.Simulator(SimulatorKind.SUNROOF))

fun ComposeContentTestRule.openSunroof() {
    onNodeWithTag(TestTags.SUNROOF_PAD).performTouchInput { swipeDown() }
}

@Composable
fun AmbientDefault() = App(Route.Simulator(SimulatorKind.AMBIENT))
