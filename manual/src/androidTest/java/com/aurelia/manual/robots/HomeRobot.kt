package com.aurelia.manual.robots

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeLeft
import androidx.compose.ui.test.swipeRight
import com.aurelia.manual.Calls
import com.aurelia.manual.TestData
import com.aurelia.manual.testing.AppComposeRule
import com.aurelia.manual.testing.BaseRobot
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.screens.HomeScreen
import org.junit.Assert.assertEquals

class HomeRobot(rule: AppComposeRule) : BaseRobot(rule) {
    val openedCategories = Calls<String>()
    val openedFeatures = Calls<String>()

    fun launch(darkTheme: Boolean = true) {
        rule.setContent {
            var dark by remember { mutableStateOf(darkTheme) }
            HomeScreen(
                categories = TestData.categories,
                featured = TestData.featured,
                darkTheme = dark,
                onCategory = openedCategories::invoke,
                onFeature = openedFeatures::invoke,
                onToggleTheme = { dark = !dark },
            )
        }
    }

    // actions
    fun swipeFeaturedLeft() { node(TestTags.FEATURED_PAGER).performTouchInput { swipeLeft() }; rule.observe() }
    fun swipeFeaturedRight() { node(TestTags.FEATURED_PAGER).performTouchInput { swipeRight() }; rule.observe() }
    fun tapFeatured(id: String) = tap(TestTags.featuredCard(id))
    fun tapCategory(id: String) = tap(TestTags.category(id))
    fun tapThemeToggle() = tap(TestTags.THEME_TOGGLE)

    // checks
    fun assertFeaturedDots(count: Int) = repeat(count) { node(TestTags.featuredDot(it)).assertIsDisplayed() }
    fun assertActiveDot(index: Int, of: Int = 3) = repeat(of) { assertSelected(TestTags.featuredDot(it), it == index) }
    fun assertFeaturedCardShown(id: String) = assertDisplayed(TestTags.featuredCard(id))
    fun assertCategoryTiles(ids: List<String>) = ids.forEach { assertDisplayed(TestTags.category(it)) }
    fun assertTheme(state: String) = assertStateDescription(TestTags.THEME_TOGGLE, state)
    fun assertOpenedFeature(id: String) = assertEquals(id, openedFeatures.last())
    fun assertOpenedCategory(id: String) = assertEquals(id, openedCategories.last())
}

fun AppComposeRule.home(block: HomeRobot.() -> Unit) = HomeRobot(this).block()
