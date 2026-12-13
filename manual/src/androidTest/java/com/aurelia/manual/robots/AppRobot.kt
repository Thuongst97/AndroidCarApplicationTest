package com.aurelia.manual.robots

import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTouchInput
import com.aurelia.manual.testing.AppComposeRule
import com.aurelia.manual.testing.BaseRobot
import com.aurelia.manual.ui.ManualApp
import com.aurelia.manual.ui.ManualStore
import com.aurelia.manual.ui.TestTags

/** Whole-app robot: drives ManualApp through the rail and real navigation. */
class AppRobot(rule: AppComposeRule) : BaseRobot(rule) {
    val store = ManualStore(darkTheme = true)

    fun launch() = rule.setRawContent { ManualApp(store) }

    fun openCategory(id: String) = tap(TestTags.category(id))
    fun openFeature(id: String) = tap(TestTags.featureCard(id))
    fun longPressFeature(id: String) { node(TestTags.featureCard(id)).performTouchInput { longClick() }; rule.observe() }
    fun back() = tap(TestTags.BACK)
    fun goHome() = tap(TestTags.RAIL_HOME)
    fun goSearch() = tap(TestTags.RAIL_SEARCH)
    fun goSaved() = tap(TestTags.RAIL_SAVED)
    fun toggleTheme() = tap(TestTags.THEME_TOGGLE)
    fun type(query: String) { node(TestTags.SEARCH_FIELD).performTextInput(query); rule.observe() }
    fun openResult(id: String) = tap(TestTags.result(id))
    fun tryIt() = tap(TestTags.TRY_IT_BUTTON)

    fun assertOn(screenTag: String) = assertDisplayed(screenTag)
    fun assertRailSelected(tag: String) = assertSelected(tag)
    fun assertTheme(state: String) = assertStateDescription(TestTags.THEME_TOGGLE, state)
}

fun AppComposeRule.app(block: AppRobot.() -> Unit) = AppRobot(this).block()
