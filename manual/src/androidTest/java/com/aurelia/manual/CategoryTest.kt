package com.aurelia.manual

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.aurelia.manual.robots.category
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** UX_SPEC §7.2, §7.3, §7.4: title and count, filter chips, empty state, long-press bookmark + Undo. */
@RunWith(AndroidJUnit4::class)
class CategoryTest {
    @get:Rule val rule = manualComposeRule()

    @Test
    fun category_opened_showsTitleAndGuideCount() = rule.category {
        launch(TestData.lighting)

        assertTitle("Lighting")
        assertCount("5 guides")
        assertFilterSelected("all")
    }

    @Test
    fun basicsFilter_selected_showsOnlyBasicsGuides() = rule.category {
        launch(TestData.lighting)

        selectFilter("basics")

        assertFilterSelected("basics")
        assertShownFeatures("ambient", "welcome", "interior")
    }

    @Test
    fun videoFilter_selected_showsOnlyGuidesWithVideo() = rule.category {
        launch(TestData.lighting)

        selectFilter("video")

        assertShownFeatures("night")
    }

    @Test
    fun filterWithNoMatch_selected_showsEmptyState() = rule.category {
        launch(TestData.care) // both Care guides are Basics

        selectFilter("advanced")

        assertEmptyState()
        assertShownFeatures()
    }

    @Test
    fun emptyState_showAllTapped_showsAllGuidesAgain() = rule.category {
        launch(TestData.care)
        selectFilter("advanced")

        tapShowAll()

        assertFilterSelected("all")
        assertNoEmptyState()
        assertShownFeatures("service", "tyres")
    }

    @Test
    fun featureCard_tapped_opensGuide() = rule.category {
        launch(TestData.lighting)

        tapFeature("ambient")

        assertOpenedFeature("ambient")
    }

    @Test
    fun featureCard_longPressed_bookmarksAndShowsSnackbar() = rule.category {
        launch(TestData.lighting)
        freezeClock()

        longPressFeature("ambient")
        waitMs(500)

        assertBookmarked("ambient", saved = true)
        assertSnackbarShown()
    }

    @Test
    fun snackbarUndo_tapped_removesBookmarkAgain() = rule.category {
        launch(TestData.lighting)
        freezeClock()
        longPressFeature("ambient")
        waitMs(500)

        tapUndo()
        waitMs(500)

        assertBookmarked("ambient", saved = false)
    }

    @Test
    fun backButton_tapped_goesBack() = rule.category {
        launch(TestData.lighting)

        tapBack()

        assertBackPressed()
    }
}
