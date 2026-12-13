package com.aurelia.manual

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.aurelia.manual.robots.app
import com.aurelia.manual.ui.TestTags
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** End-to-end flows through ManualApp (rail + navigation), UX_SPEC §3 and §7.4, §7.11. */
@RunWith(AndroidJUnit4::class)
class NavigationTest {
    @get:Rule val rule = manualComposeRule()

    @Test
    fun app_launched_startsOnHomeWithHomeRailSelected() = rule.app {
        launch()

        assertOn(TestTags.HOME_SCREEN)
        assertRailSelected(TestTags.RAIL_HOME)
    }

    @Test
    fun homeToCategoryToGuide_backTwice_returnsHome() = rule.app {
        launch()
        openCategory("lighting")
        assertOn(TestTags.CATEGORY_SCREEN)
        openFeature("ambient")
        assertOn(TestTags.GUIDE_SCREEN)

        back()
        back()

        assertOn(TestTags.HOME_SCREEN)
    }

    @Test
    fun guideBookmarkedInCategory_openSaved_showsIt() = rule.app {
        launch()
        openCategory("lighting")

        longPressFeature("ambient")
        goSaved()

        assertOn(TestTags.SAVED_SCREEN)
        assertDisplayed(TestTags.saved("ambient"))
    }

    @Test
    fun searchResult_tryIt_opensSunroofSimulator() = rule.app {
        launch()
        goSearch()
        type("sunroof")
        openResult("sunroof")
        assertOn(TestTags.GUIDE_SCREEN)

        tryIt()

        assertOn(TestTags.SIM_SUNROOF)
    }

    @Test
    fun themeSwitchedToDay_afterNavigating_staysDay() = rule.app {
        launch()

        toggleTheme()
        openCategory("lighting")
        back()

        assertTheme("Day")
    }
}
