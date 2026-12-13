package com.aurelia.manual

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.aurelia.manual.robots.home
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** UX_SPEC §7.1, §7.2, §7.11: featured carousel, category tiles, theme toggle. */
@RunWith(AndroidJUnit4::class)
class HomeTest {
    @get:Rule val rule = manualComposeRule()

    @Test
    fun home_opened_showsFirstFeaturedCardAndSixCategories() = rule.home {
        launch()

        assertFeaturedCardShown("sunroof")
        assertFeaturedDots(3)
        assertActiveDot(0)
        assertCategoryTiles(listOf("assist", "comfort", "lighting", "infotainment", "safety", "care"))
    }

    @Test
    fun featuredPager_swipedLeft_movesActiveDotToSecondCard() = rule.home {
        launch()

        swipeFeaturedLeft()

        assertActiveDot(1)
        assertFeaturedCardShown("ambient")
    }

    @Test
    fun featuredPager_swipedLeftThenRight_returnsToFirstCard() = rule.home {
        launch()

        swipeFeaturedLeft()
        swipeFeaturedRight()

        assertActiveDot(0)
    }

    @Test
    fun featuredCard_tapped_opensItsGuide() = rule.home {
        launch()

        tapFeatured("sunroof")

        assertOpenedFeature("sunroof")
    }

    @Test
    fun categoryTile_tapped_opensThatCategory() = rule.home {
        launch()

        tapCategory("lighting")

        assertOpenedCategory("lighting")
    }

    @Test
    fun themeToggle_tapped_switchesNightToDay() = rule.home {
        launch(darkTheme = true)
        assertTheme("Night")

        tapThemeToggle()

        assertTheme("Day")
    }
}
