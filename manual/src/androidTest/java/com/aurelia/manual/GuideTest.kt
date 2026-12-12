package com.aurelia.manual

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.aurelia.manual.robots.guide
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** UX_SPEC §7.5: step pager (swipe and buttons), "Step n of N", Done, Try it, bookmark. */
@RunWith(AndroidJUnit4::class)
class GuideTest {
    @get:Rule val rule = manualComposeRule()

    @Test
    fun guide_opened_showsStepOneOfFourWithPreviousDisabled() = rule.guide {
        launch(TestData.ambient)

        assertStep(1, of = 4)
        assertPreviousEnabled(false)
        assertNextLabel("Next")
    }

    @Test
    fun nextButton_tapped_showsStepTwo() = rule.guide {
        launch(TestData.ambient)

        tapNext()

        assertStep(2, of = 4)
        assertPreviousEnabled(true)
    }

    @Test
    fun stepPager_swipedLeft_showsStepTwo() = rule.guide {
        launch(TestData.ambient)

        swipeToNextStep()

        assertStep(2, of = 4)
    }

    @Test
    fun previousButton_tappedAfterNext_returnsToStepOne() = rule.guide {
        launch(TestData.ambient)
        tapNext()

        tapPrevious()

        assertStep(1, of = 4)
    }

    @Test
    fun lastStep_reached_nextBecomesDone() = rule.guide {
        launch(TestData.ambient)

        tapNext(times = 3)

        assertStep(4, of = 4)
        assertNextLabel("Done")
    }

    @Test
    fun doneButton_tapped_finishesGuide() = rule.guide {
        launch(TestData.ambient)
        tapNext(times = 3)

        tapNext() // "Done"

        assertDoneCalled()
    }

    @Test
    fun featureWithSimulator_tryItTapped_opensSimulator() = rule.guide {
        launch(TestData.ambient)

        assertTryItShown()
        tapTryIt()

        assertTryItCalled()
    }

    @Test
    fun featureWithoutSimulator_opened_hasNoTryIt() = rule.guide {
        launch(TestData.headlights)

        assertNoTryIt()
    }

    @Test
    fun bookmarkButton_tapped_togglesBookmark() = rule.guide {
        launch(TestData.ambient, bookmarked = false)
        assertBookmarkState(saved = false)

        tapBookmark()

        assertBookmarkToggled()
    }
}
