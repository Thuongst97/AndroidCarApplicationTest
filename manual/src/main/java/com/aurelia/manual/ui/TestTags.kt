package com.aurelia.manual.ui

/**
 * Test contract: the tags the Compose tests use (doc/manual-app/UX_SPEC.md §6). They are also the
 * layer names in the Figma file. Changing a tag here is a contract change: update the spec and
 * ask before touching the locked tests.
 */
object TestTags {
    // Rail
    const val RAIL = "rail"
    const val RAIL_HOME = "rail_home"
    const val RAIL_SEARCH = "rail_search"
    const val RAIL_SAVED = "rail_saved"
    const val BACK = "back"
    const val SNACKBAR = "snackbar"
    const val SNACKBAR_UNDO = "snackbar_undo"

    // Home
    const val HOME_SCREEN = "home_screen"
    const val THEME_TOGGLE = "theme_toggle"
    const val FEATURED_PAGER = "featured_pager"
    fun featuredCard(id: String) = "featured_card_$id"
    fun featuredDot(n: Int) = "featured_dot_$n"
    fun category(id: String) = "category_$id"

    // Category
    const val CATEGORY_SCREEN = "category_screen"
    const val CATEGORY_TITLE = "category_title"
    const val CATEGORY_COUNT = "category_count"
    fun filterChip(filter: String) = "filter_chip_$filter"
    const val FEATURE_LIST = "feature_list"
    const val FEATURE_CARD_PREFIX = "feature_card_"
    fun featureCard(id: String) = "$FEATURE_CARD_PREFIX$id"
    fun bookmark(id: String) = "bookmark_$id"
    const val EMPTY_STATE = "empty_state"
    const val SHOW_ALL = "show_all"

    // Guide
    const val GUIDE_SCREEN = "guide_screen"
    const val STEP_PAGER = "step_pager"
    fun step(n: Int) = "step_$n"
    const val STEP_PROGRESS = "step_progress"
    const val PREV_BUTTON = "prev_button"
    const val NEXT_BUTTON = "next_button"
    const val TRY_IT_BUTTON = "try_it_button"
    const val GUIDE_BOOKMARK = "guide_bookmark"

    // Simulators
    const val SIM_GOAL = "sim_goal"
    const val SIM_SUCCESS = "sim_success"
    const val SIM_SUNROOF = "sim_sunroof"
    const val SUNROOF_PAD = "sunroof_pad"
    const val SUNROOF_STATUS = "sunroof_status"
    const val SIM_AMBIENT = "sim_ambient"
    const val HUE_SLIDER = "hue_slider"
    const val BRIGHTNESS_SLIDER = "brightness_slider"
    const val AMBIENT_PREVIEW = "ambient_preview"
    const val AMBIENT_VALUE = "ambient_value"
    const val SIM_MASSAGE = "sim_massage"
    const val PROGRAM_LIST = "program_list"
    fun program(id: String) = "program_$id"
    fun intensity(level: Int) = "intensity_$level"
    const val MASSAGE_TOGGLE = "massage_toggle"
    const val MASSAGE_TIMER = "massage_timer"

    // Search
    const val SEARCH_SCREEN = "search_screen"
    const val SEARCH_FIELD = "search_field"
    fun recent(n: Int) = "recent_$n"
    const val SEARCH_RESULTS = "search_results"
    const val RESULT_PREFIX = "result_"
    fun result(id: String) = "$RESULT_PREFIX$id"
    const val NO_RESULTS = "no_results"

    // Saved
    const val SAVED_SCREEN = "saved_screen"
    const val SAVED_LIST = "saved_list"
    const val SAVED_PREFIX = "saved_"
    fun saved(id: String) = "$SAVED_PREFIX$id"
    const val SAVED_EMPTY = "saved_empty"
}
