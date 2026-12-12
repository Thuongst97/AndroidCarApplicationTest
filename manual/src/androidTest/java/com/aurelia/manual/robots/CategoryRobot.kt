package com.aurelia.manual.robots

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.performTouchInput
import com.aurelia.manual.Calls
import com.aurelia.manual.TestData
import com.aurelia.manual.domain.Category
import com.aurelia.manual.testing.AppComposeRule
import com.aurelia.manual.testing.BaseRobot
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.screens.CategoryScreen
import org.junit.Assert.assertEquals

class CategoryRobot(rule: AppComposeRule) : BaseRobot(rule) {
    val backs = Calls<Unit>()
    val openedFeatures = Calls<String>()

    /** Hosts the bookmark list like ManualStore does (newest first), so Undo can be observed. */
    fun launch(category: Category = TestData.lighting, bookmarks: List<String> = emptyList()) {
        rule.setContent {
            var saved by remember { mutableStateOf(bookmarks) }
            CategoryScreen(
                category = category,
                features = TestData.featuresIn(category.id),
                bookmarks = saved,
                completed = emptySet(),
                onBack = { backs(Unit) },
                onFeature = openedFeatures::invoke,
                onToggleBookmark = { id -> saved = if (id in saved) saved - id else listOf(id) + saved },
            )
        }
    }

    /**
     * Freeze the virtual clock: the snackbar waits on a delay, and the auto-advancing test clock
     * would otherwise skip straight past it. Advance by hand with [waitMs].
     */
    fun freezeClock() { rule.mainClock.autoAdvance = false }
    fun waitMs(ms: Long) = rule.mainClock.advanceTimeBy(ms)

    // actions
    fun selectFilter(filter: String) = tap(TestTags.filterChip(filter))
    fun tapFeature(id: String) = tap(TestTags.featureCard(id))
    fun longPressFeature(id: String) { node(TestTags.featureCard(id)).performTouchInput { longClick() }; rule.observe() }
    fun tapUndo() = tap(TestTags.SNACKBAR_UNDO)
    fun tapShowAll() = tap(TestTags.SHOW_ALL)
    fun tapBack() = tap(TestTags.BACK)

    // checks
    fun assertTitle(title: String) = assertText(TestTags.CATEGORY_TITLE, title)
    fun assertCount(text: String) = assertText(TestTags.CATEGORY_COUNT, text)
    fun assertFilterSelected(filter: String) = assertSelected(TestTags.filterChip(filter))
    fun assertShownFeatures(vararg ids: String) = assertEquals(ids.toList(), taggedIds(TestTags.FEATURE_CARD_PREFIX))
    fun assertEmptyState() = assertDisplayed(TestTags.EMPTY_STATE)
    fun assertNoEmptyState() = assertNotPresent(TestTags.EMPTY_STATE)
    fun assertBookmarked(id: String, saved: Boolean) = assertStateDescription(TestTags.bookmark(id), if (saved) "Saved" else "Not saved")
    fun assertSnackbarShown() = assertDisplayed(TestTags.SNACKBAR)
    fun assertOpenedFeature(id: String) = assertEquals(id, openedFeatures.last())
    fun assertBackPressed() = assertEquals(1, backs.count)
}

fun AppComposeRule.category(block: CategoryRobot.() -> Unit) = CategoryRobot(this).block()
