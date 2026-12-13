package com.aurelia.manual.robots

import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeLeft
import com.aurelia.manual.Calls
import com.aurelia.manual.TestData
import com.aurelia.manual.domain.Feature
import com.aurelia.manual.testing.AppComposeRule
import com.aurelia.manual.testing.BaseRobot
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.screens.SavedScreen
import com.aurelia.manual.ui.screens.SearchScreen
import org.junit.Assert.assertEquals

class SearchRobot(rule: AppComposeRule) : BaseRobot(rule) {
    val openedResults = Calls<String>()

    fun launch() = rule.setContent {
        SearchScreen(recent = TestData.recent, search = TestData::search, onResult = openedResults::invoke)
    }

    fun type(query: String) { node(TestTags.SEARCH_FIELD).performTextInput(query); rule.observe() }
    fun tapRecent(n: Int) = tap(TestTags.recent(n))
    fun tapResult(id: String) = tap(TestTags.result(id))

    fun assertResultShown(id: String) = assertDisplayed(TestTags.result(id))
    fun assertNoResults() = assertDisplayed(TestTags.NO_RESULTS)
    fun assertNoNoResultsMessage() = assertNotPresent(TestTags.NO_RESULTS)
    fun assertOpenedResult(id: String) = assertEquals(id, openedResults.last())
}

fun AppComposeRule.search(block: SearchRobot.() -> Unit) = SearchRobot(this).block()

class SavedRobot(rule: AppComposeRule) : BaseRobot(rule) {
    val opened = Calls<String>()
    val removed = Calls<String>()

    fun launch(features: List<Feature>) = rule.setContent {
        SavedScreen(features = features, onOpen = opened::invoke, onRemove = removed::invoke)
    }

    fun tapSaved(id: String) = tap(TestTags.saved(id))
    fun swipeAway(id: String) { node(TestTags.saved(id)).performTouchInput { swipeLeft() }; rule.observe() }

    fun assertEmpty() = assertDisplayed(TestTags.SAVED_EMPTY)
    fun assertShown(vararg ids: String) = assertEquals(ids.toList(), taggedIds(TestTags.SAVED_PREFIX).filter { it != "screen" && it != "list" && it != "empty" })
    fun assertOpened(id: String) = assertEquals(id, opened.last())
    fun assertRemoved(id: String) = assertEquals(id, removed.last())
}

fun AppComposeRule.saved(block: SavedRobot.() -> Unit) = SavedRobot(this).block()
