package com.aurelia.manual

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.aurelia.manual.robots.saved
import com.aurelia.manual.robots.search
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** UX_SPEC §7.9 (Search) and the Saved list. */
@RunWith(AndroidJUnit4::class)
class SearchSavedTest {
    @get:Rule val rule = manualComposeRule()

    @Test
    fun search_typedLight_listsAmbientLight() = rule.search {
        launch()

        type("light")

        assertResultShown("ambient")
        assertNoNoResultsMessage()
    }

    @Test
    fun search_typedNonsense_showsNoResults() = rule.search {
        launch()

        type("xyz")

        assertNoResults()
    }

    @Test
    fun recentChip_tapped_searchesForIt() = rule.search {
        launch()

        tapRecent(0) // "Sunroof"

        assertResultShown("sunroof")
    }

    @Test
    fun searchResult_tapped_opensGuide() = rule.search {
        launch()
        type("light")

        tapResult("ambient")

        assertOpenedResult("ambient")
    }

    @Test
    fun saved_noBookmarks_showsEmptyHint() = rule.saved {
        launch(emptyList())

        assertEmpty()
    }

    @Test
    fun saved_twoBookmarks_listsThemInOrder() = rule.saved {
        launch(listOf(TestData.ambient, TestData.sunroof))

        assertShown("ambient", "sunroof")
    }

    @Test
    fun savedItem_tapped_opensGuide() = rule.saved {
        launch(listOf(TestData.ambient))

        tapSaved("ambient")

        assertOpened("ambient")
    }

    @Test
    fun savedItem_swipedLeft_isRemoved() = rule.saved {
        launch(listOf(TestData.ambient, TestData.sunroof))

        swipeAway("ambient")

        assertRemoved("ambient")
    }
}
