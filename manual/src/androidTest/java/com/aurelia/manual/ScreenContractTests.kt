package com.aurelia.manual

import androidx.compose.runtime.Composable
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.screens.AmbientSimulator
import com.aurelia.manual.ui.screens.CategoryScreen
import com.aurelia.manual.ui.screens.GuideScreen
import com.aurelia.manual.ui.screens.HomeScreen
import com.aurelia.manual.ui.screens.MassageSimulator
import com.aurelia.manual.ui.screens.SavedScreen
import com.aurelia.manual.ui.screens.SearchScreen
import com.aurelia.manual.ui.screens.SunroofSimulator

// One contract class per screen: 6 generic UI-standard checks + the screen's required tags.

class HomeScreenContractTest : ManualScreenContract() {
    override val requiredTags = listOf(TestTags.HOME_SCREEN, TestTags.THEME_TOGGLE, TestTags.FEATURED_PAGER,
        TestTags.featuredCard("sunroof"), TestTags.featuredDot(0), TestTags.category("lighting"))
    @Composable override fun Content() =
        HomeScreen(TestData.categories, TestData.featured, darkTheme = true, onCategory = {}, onFeature = {}, onToggleTheme = {})
}

class CategoryScreenContractTest : ManualScreenContract() {
    override val requiredTags = listOf(TestTags.CATEGORY_SCREEN, TestTags.BACK, TestTags.CATEGORY_TITLE,
        TestTags.filterChip("all"), TestTags.FEATURE_LIST, TestTags.featureCard("ambient"), TestTags.bookmark("ambient"))
    @Composable override fun Content() = CategoryScreen(TestData.lighting, TestData.featuresIn("lighting"),
        bookmarks = listOf("ambient"), completed = setOf("welcome"), onBack = {}, onFeature = {}, onToggleBookmark = {})
}

class GuideScreenContractTest : ManualScreenContract() {
    override val requiredTags = listOf(TestTags.GUIDE_SCREEN, TestTags.BACK, TestTags.STEP_PAGER, TestTags.STEP_PROGRESS,
        TestTags.PREV_BUTTON, TestTags.NEXT_BUTTON, TestTags.TRY_IT_BUTTON, TestTags.GUIDE_BOOKMARK)
    @Composable override fun Content() =
        GuideScreen(TestData.ambient, bookmarked = true, onBack = {}, onToggleBookmark = {}, onTryIt = {}, onDone = {})
}

class SunroofSimulatorContractTest : ManualScreenContract() {
    override val requiredTags = listOf(TestTags.SIM_SUNROOF, TestTags.BACK, TestTags.SUNROOF_PAD, TestTags.SUNROOF_STATUS, TestTags.SIM_GOAL)
    @Composable override fun Content() = SunroofSimulator(onBack = {})
}

class AmbientSimulatorContractTest : ManualScreenContract() {
    override val requiredTags = listOf(TestTags.SIM_AMBIENT, TestTags.BACK, TestTags.HUE_SLIDER, TestTags.BRIGHTNESS_SLIDER,
        TestTags.AMBIENT_PREVIEW, TestTags.AMBIENT_VALUE)
    @Composable override fun Content() = AmbientSimulator(onBack = {})
}

class MassageSimulatorContractTest : ManualScreenContract() {
    override val requiredTags = listOf(TestTags.SIM_MASSAGE, TestTags.BACK, TestTags.PROGRAM_LIST, TestTags.program("wave"),
        TestTags.intensity(1), TestTags.MASSAGE_TOGGLE, TestTags.MASSAGE_TIMER)
    @Composable override fun Content() = MassageSimulator(TestData.programs, onBack = {})
}

class SearchScreenContractTest : ManualScreenContract() {
    override val requiredTags = listOf(TestTags.SEARCH_SCREEN, TestTags.SEARCH_FIELD, TestTags.recent(0))
    @Composable override fun Content() = SearchScreen(TestData.recent, TestData::search, onResult = {})
}

class SavedScreenContractTest : ManualScreenContract() {
    override val requiredTags = listOf(TestTags.SAVED_SCREEN, TestTags.SAVED_LIST, TestTags.saved("ambient"))
    @Composable override fun Content() = SavedScreen(listOf(TestData.ambient, TestData.sunroof), onOpen = {}, onRemove = {})
}
