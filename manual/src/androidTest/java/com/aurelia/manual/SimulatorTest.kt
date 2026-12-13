package com.aurelia.manual

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.aurelia.manual.robots.ambient
import com.aurelia.manual.robots.massage
import com.aurelia.manual.robots.sunroof
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** UX_SPEC §7.6–7.8: the three "Try it" simulators. */
@RunWith(AndroidJUnit4::class)
class SimulatorTest {
    @get:Rule val rule = manualComposeRule()

    // ---- Sunroof (§7.6) --------------------------------------------------------------------
    @Test
    fun sunroof_opened_isClosedWithGoalAndNoSuccess() = rule.sunroof {
        launch()

        assertStatus("Sunroof closed · 0%")
        assertGoalShown()
        assertNoSuccess()
    }

    @Test
    fun sunroofPad_swipedDown_opensFullyAndShowsSuccess() = rule.sunroof {
        launch()

        swipeDownOnPad()

        assertStatus("Sunroof open · 100%")
        assertSuccessShown()
    }

    @Test
    fun sunroofPad_swipedUpAfterOpening_closesAgain() = rule.sunroof {
        launch()
        swipeDownOnPad()

        swipeUpOnPad()

        assertStatus("Sunroof closed · 0%")
    }

    // ---- Ambient light (§7.7) ----------------------------------------------------------------
    @Test
    fun ambient_opened_showsCopperAtSeventyPercent() = rule.ambient {
        launch()

        assertValue("Copper · 70%")
        assertPreviewShown()
    }

    @Test
    fun hueBar_tappedAtIceBlue_changesColourName() = rule.ambient {
        launch()

        tapHueAt(0.62f)

        assertValue("Ice blue · 70%")
    }

    @Test
    fun brightness_setToForty_changesPercentage() = rule.ambient {
        launch()

        setBrightness(0.4f)

        assertValue("Copper · 40%")
    }

    // ---- Massage (§7.8) ---------------------------------------------------------------------
    @Test
    fun massage_opened_showsEightMinutesAndStart() = rule.massage {
        launch()

        assertTimer("08:00")
        assertToggleLabel("Start")
    }

    @Test
    fun massage_programAndIntensityChosen_areSelected() = rule.massage {
        launch()

        chooseProgram("wave")
        chooseIntensity(3)

        assertProgramSelected("wave")
        assertIntensitySelected(3)
    }

    @Test
    fun massage_started_timerCountsDown() = rule.massage {
        launch()
        chooseProgram("wave")
        chooseIntensity(3)
        freezeClock()

        tapStartStop()
        waitMs(3_500)

        assertTimer("07:57")
        assertToggleLabel("Stop")
    }

    @Test
    fun massage_stopped_resetsTimer() = rule.massage {
        launch()
        freezeClock()
        tapStartStop()
        waitMs(3_500)

        tapStartStop()
        waitMs(100)

        assertTimer("08:00")
        assertToggleLabel("Start")
    }
}
