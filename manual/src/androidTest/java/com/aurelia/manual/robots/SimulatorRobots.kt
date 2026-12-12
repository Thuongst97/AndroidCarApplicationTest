package com.aurelia.manual.robots

import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.assert
import androidx.compose.ui.test.click
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.percentOffset
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeDown
import androidx.compose.ui.test.swipeUp
import com.aurelia.manual.TestData
import com.aurelia.manual.testing.AppComposeRule
import com.aurelia.manual.testing.BaseRobot
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.screens.AmbientSimulator
import com.aurelia.manual.ui.screens.MassageSimulator
import com.aurelia.manual.ui.screens.SunroofSimulator

class SunroofRobot(rule: AppComposeRule) : BaseRobot(rule) {
    fun launch() = rule.setContent { SunroofSimulator(onBack = {}) }

    fun swipeDownOnPad() { node(TestTags.SUNROOF_PAD).performTouchInput { swipeDown() }; rule.observe() }
    fun swipeUpOnPad() { node(TestTags.SUNROOF_PAD).performTouchInput { swipeUp() }; rule.observe() }

    fun assertStatus(text: String) = assertText(TestTags.SUNROOF_STATUS, text)
    fun assertGoalShown() = assertDisplayed(TestTags.SIM_GOAL)
    fun assertSuccessShown() = assertDisplayed(TestTags.SIM_SUCCESS)
    fun assertNoSuccess() = assertNotPresent(TestTags.SIM_SUCCESS)
}

fun AppComposeRule.sunroof(block: SunroofRobot.() -> Unit) = SunroofRobot(this).block()

class AmbientRobot(rule: AppComposeRule) : BaseRobot(rule) {
    fun launch() = rule.setContent { AmbientSimulator(onBack = {}) }

    /** A finger tap at [fraction] of the hue bar's width, like a driver would do. */
    fun tapHueAt(fraction: Float) { node(TestTags.HUE_SLIDER).performTouchInput { click(percentOffset(fraction, 0.5f)) }; rule.observe() }

    /** Sets the brightness through the slider's accessibility action (what TalkBack/rotary use). */
    fun setBrightness(value: Float) { node(TestTags.BRIGHTNESS_SLIDER).performSemanticsAction(SemanticsActions.SetProgress) { it(value) }; rule.observe() }

    fun assertValue(text: String) = assertText(TestTags.AMBIENT_VALUE, text)
    fun assertPreviewShown() = assertDisplayed(TestTags.AMBIENT_PREVIEW)
}

fun AppComposeRule.ambient(block: AmbientRobot.() -> Unit) = AmbientRobot(this).block()

class MassageRobot(rule: AppComposeRule) : BaseRobot(rule) {
    fun launch() = rule.setContent { MassageSimulator(programs = TestData.programs, onBack = {}) }

    /** The countdown ticks on a delay loop: freeze the virtual clock and move it by hand. */
    fun freezeClock() { rule.mainClock.autoAdvance = false }
    fun waitMs(ms: Long) = rule.mainClock.advanceTimeBy(ms)

    fun chooseProgram(id: String) = tap(TestTags.program(id))
    fun chooseIntensity(level: Int) = tap(TestTags.intensity(level))
    fun tapStartStop() = tap(TestTags.MASSAGE_TOGGLE)

    fun assertTimer(text: String) = assertText(TestTags.MASSAGE_TIMER, text)
    fun assertToggleLabel(label: String) { node(TestTags.MASSAGE_TOGGLE).assert(hasText(label)) }
    fun assertProgramSelected(id: String) = assertSelected(TestTags.program(id))
    fun assertIntensitySelected(level: Int) = assertSelected(TestTags.intensity(level))
}

fun AppComposeRule.massage(block: MassageRobot.() -> Unit) = MassageRobot(this).block()
