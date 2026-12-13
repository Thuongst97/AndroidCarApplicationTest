package com.aurelia.manual.robots

import androidx.compose.ui.test.assert
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeLeft
import androidx.compose.ui.test.swipeRight
import com.aurelia.manual.Calls
import com.aurelia.manual.TestData
import com.aurelia.manual.domain.Feature
import com.aurelia.manual.testing.AppComposeRule
import com.aurelia.manual.testing.BaseRobot
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.screens.GuideScreen
import org.junit.Assert.assertEquals

class GuideRobot(rule: AppComposeRule) : BaseRobot(rule) {
    val backs = Calls<Unit>()
    val bookmarkToggles = Calls<Unit>()
    val tryIts = Calls<Unit>()
    val dones = Calls<Unit>()

    fun launch(feature: Feature = TestData.ambient, bookmarked: Boolean = false) {
        rule.setContent {
            GuideScreen(
                feature = feature,
                bookmarked = bookmarked,
                onBack = { backs(Unit) },
                onToggleBookmark = { bookmarkToggles(Unit) },
                onTryIt = { tryIts(Unit) },
                onDone = { dones(Unit) },
            )
        }
    }

    // actions
    fun tapNext(times: Int = 1) = repeat(times) { tap(TestTags.NEXT_BUTTON) }
    fun tapPrevious() = tap(TestTags.PREV_BUTTON)
    fun swipeToNextStep() { node(TestTags.STEP_PAGER).performTouchInput { swipeLeft() }; rule.observe() }
    fun swipeToPreviousStep() { node(TestTags.STEP_PAGER).performTouchInput { swipeRight() }; rule.observe() }
    fun tapTryIt() = tap(TestTags.TRY_IT_BUTTON)
    fun tapBookmark() = tap(TestTags.GUIDE_BOOKMARK)

    // checks
    fun assertStep(n: Int, of: Int) {
        assertText(TestTags.STEP_PROGRESS, "Step $n of $of")
        assertDisplayed(TestTags.step(n))
    }
    fun assertPreviousEnabled(enabled: Boolean) =
        if (enabled) node(TestTags.PREV_BUTTON).assertIsEnabled() else node(TestTags.PREV_BUTTON).assertIsNotEnabled()
    fun assertNextLabel(label: String) { node(TestTags.NEXT_BUTTON).assert(hasText(label)) }
    fun assertTryItShown() = assertDisplayed(TestTags.TRY_IT_BUTTON)
    fun assertNoTryIt() = assertNotPresent(TestTags.TRY_IT_BUTTON)
    fun assertBookmarkState(saved: Boolean) = assertStateDescription(TestTags.GUIDE_BOOKMARK, if (saved) "Saved" else "Not saved")
    fun assertDoneCalled() = assertEquals(1, dones.count)
    fun assertTryItCalled() = assertEquals(1, tryIts.count)
    fun assertBookmarkToggled() = assertEquals(1, bookmarkToggles.count)
}

fun AppComposeRule.guide(block: GuideRobot.() -> Unit) = GuideRobot(this).block()
