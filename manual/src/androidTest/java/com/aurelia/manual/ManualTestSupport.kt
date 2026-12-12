package com.aurelia.manual

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.unit.dp
import com.aurelia.manual.data.ManualCatalog
import com.aurelia.manual.testing.ComposeTestConfig
import com.aurelia.manual.testing.ScreenContractTest
import com.aurelia.manual.testing.createAppComposeRule
import com.aurelia.manual.ui.theme.Manual
import com.aurelia.manual.ui.theme.ManualTheme
import org.junit.Test

/** Manual UI standards (UX_SPEC §7.10): automotive 64dp targets, font scale capped at 1.3×. */
val ManualTestConfig = ComposeTestConfig(
    minTouchTarget = 64.dp,
    defaultFontScale = 1f,
    maxFontScale = 1.3f,
    themeWrapper = { darkTheme, content ->
        ManualTheme(darkTheme = darkTheme) {
            Box(Modifier.fillMaxSize().background(Manual.colors.bg)) { content() }
        }
    },
)

/** `@get:Rule val rule = manualComposeRule()` */
fun manualComposeRule() = createAppComposeRule(ManualTestConfig)

/**
 * Base class for per-screen contract tests. On top of the generic UI standards it checks that the
 * screen shows every tag of its test contract (UX_SPEC §6), so a stub screen fails here too.
 */
abstract class ManualScreenContract : ScreenContractTest(ManualTestConfig) {

    /** Tags from UX_SPEC §6 that must be on screen with the sample data. */
    abstract val requiredTags: List<String>

    @Test
    fun contract_showsRequiredTags() {
        rule.setContent { Content() }
        requiredTags.forEach { tag -> rule.onNode(hasTestTag(tag)).assertIsDisplayed() }
    }
}

/** Records callback invocations so tests can assert on them: `calls.last()`, `calls.count`. */
class Calls<T> {
    val values = mutableListOf<T>()
    operator fun invoke(value: T) { values += value }
    val count get() = values.size
    fun last(): T? = values.lastOrNull()
}

/** Shared fixtures: the real catalog, so tests and app agree on ids and texts. */
object TestData {
    val categories = ManualCatalog.categories
    val featured = ManualCatalog.featured
    val lighting = ManualCatalog.category("lighting")
    val care = ManualCatalog.category("care")
    val ambient = ManualCatalog.feature("ambient")          // 4 steps, Basics, simulator
    val headlights = ManualCatalog.feature("headlights")    // 2 steps, Advanced, no simulator
    val sunroof = ManualCatalog.feature("sunroof")
    val programs = ManualCatalog.massagePrograms
    val recent = ManualCatalog.recentSearches
    fun featuresIn(categoryId: String) = ManualCatalog.featuresIn(categoryId)
    fun search(query: String) = ManualCatalog.search(query)
}
