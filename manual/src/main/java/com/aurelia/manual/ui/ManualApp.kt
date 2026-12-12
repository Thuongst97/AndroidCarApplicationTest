package com.aurelia.manual.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.aurelia.manual.ui.theme.ManualTheme

// PHASE 2 (contract): app shell. Phase 4 adds the rail and navigation between the screens.

/** The whole app: left rail (Home, Search, Saved) and the screen graph from the spec. */
@Composable
fun ManualApp(store: ManualStore = remember { ManualStore() }) {
    ManualTheme(darkTheme = store.darkTheme) {
        Box(Modifier.fillMaxSize().testTag(TestTags.HOME_SCREEN))
    }
}
