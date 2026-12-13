package com.aurelia.manual.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

/** App-wide state shared by the screens: theme, bookmarks, completed guides. */
class ManualStore(darkTheme: Boolean = true) {
    var darkTheme by mutableStateOf(darkTheme)
        private set
    var bookmarks by mutableStateOf(listOf<String>())
        private set
    var completed by mutableStateOf(setOf<String>())
        private set

    fun toggleTheme() { darkTheme = !darkTheme }

    /** Adds or removes [featureId]; newest bookmark first. */
    fun toggleBookmark(featureId: String) {
        bookmarks = if (featureId in bookmarks) bookmarks - featureId else listOf(featureId) + bookmarks
    }

    fun markCompleted(featureId: String) { completed = completed + featureId }
}
