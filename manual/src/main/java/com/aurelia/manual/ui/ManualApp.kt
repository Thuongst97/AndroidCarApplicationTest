package com.aurelia.manual.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.aurelia.manual.data.ManualCatalog
import com.aurelia.manual.domain.SimulatorKind
import com.aurelia.manual.ui.screens.AmbientSimulator
import com.aurelia.manual.ui.screens.CategoryScreen
import com.aurelia.manual.ui.screens.GuideScreen
import com.aurelia.manual.ui.screens.HomeScreen
import com.aurelia.manual.ui.screens.MassageSimulator
import com.aurelia.manual.ui.screens.SavedScreen
import com.aurelia.manual.ui.screens.SearchScreen
import com.aurelia.manual.ui.screens.SunroofSimulator
import com.aurelia.manual.ui.theme.Manual
import com.aurelia.manual.ui.theme.ManualDimens
import com.aurelia.manual.ui.theme.ManualTheme
import com.aurelia.manual.ui.theme.ManualType

/** Screens of the navigation graph (UX_SPEC §3). */
sealed interface Route {
    data object Home : Route
    data object Search : Route
    data object Saved : Route
    data class Category(val id: String) : Route
    data class Guide(val featureId: String) : Route
    data class Simulator(val kind: SimulatorKind) : Route
}

/** A tiny back stack: rail destinations reset it, everything else pushes; back pops. */
class Navigator(start: Route = Route.Home) {
    var stack by mutableStateOf(listOf(start))
        private set
    val current: Route get() = stack.last()
    val root: Route get() = stack.first()
    fun push(route: Route) { stack = stack + route }
    fun pop(): Boolean = if (stack.size > 1) { stack = stack.dropLast(1); true } else false
    fun reset(route: Route) { stack = listOf(route) }
}

/** The whole app: left rail (Home, Search, Saved) and the screen graph from the spec. */
@Composable
fun ManualApp(store: ManualStore = remember { ManualStore() }, nav: Navigator = remember { Navigator() }) {
    ManualTheme(darkTheme = store.darkTheme) {
        BackHandler(enabled = nav.stack.size > 1) { nav.pop() }
        Row(Modifier.fillMaxSize().background(Manual.colors.bg)) {
            Rail(selected = nav.root, onSelect = nav::reset)
            Box(Modifier.weight(1f).fillMaxHeight()) { Destination(nav, store) }
        }
    }
}

@Composable
private fun Destination(nav: Navigator, store: ManualStore) {
    when (val route = nav.current) {
        Route.Home -> HomeScreen(
            categories = ManualCatalog.categories,
            featured = ManualCatalog.featured,
            darkTheme = store.darkTheme,
            onCategory = { nav.push(Route.Category(it)) },
            onFeature = { nav.push(Route.Guide(it)) },
            onToggleTheme = store::toggleTheme,
        )
        is Route.Category -> CategoryScreen(
            category = ManualCatalog.category(route.id),
            features = ManualCatalog.featuresIn(route.id),
            bookmarks = store.bookmarks,
            completed = store.completed,
            onBack = { nav.pop() },
            onFeature = { nav.push(Route.Guide(it)) },
            onToggleBookmark = store::toggleBookmark,
        )
        is Route.Guide -> {
            val feature = ManualCatalog.feature(route.featureId)
            GuideScreen(
                feature = feature,
                bookmarked = feature.id in store.bookmarks,
                onBack = { nav.pop() },
                onToggleBookmark = { store.toggleBookmark(feature.id) },
                onTryIt = { feature.simulator?.let { nav.push(Route.Simulator(it)) } },
                onDone = { store.markCompleted(feature.id); nav.pop() },
            )
        }
        is Route.Simulator -> when (route.kind) {
            SimulatorKind.SUNROOF -> SunroofSimulator(onBack = { nav.pop() })
            SimulatorKind.AMBIENT -> AmbientSimulator(onBack = { nav.pop() })
            SimulatorKind.MASSAGE -> MassageSimulator(ManualCatalog.massagePrograms, onBack = { nav.pop() })
        }
        Route.Search -> SearchScreen(
            recent = ManualCatalog.recentSearches,
            search = ManualCatalog::search,
            onResult = { nav.push(Route.Guide(it)) },
        )
        Route.Saved -> SavedScreen(
            features = store.bookmarks.map(ManualCatalog::feature),
            onOpen = { nav.push(Route.Guide(it)) },
            onRemove = store::toggleBookmark,
        )
    }
}

@Composable
private fun Rail(selected: Route, onSelect: (Route) -> Unit) {
    val c = Manual.colors
    Column(
        Modifier.width(ManualDimens.rail).fillMaxHeight().background(c.surface).testTag(TestTags.RAIL).padding(top = 20.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text("M", style = ManualType.title, color = c.accent)
        RailItem(Icons.Outlined.Home, "Home", selected == Route.Home, TestTags.RAIL_HOME) { onSelect(Route.Home) }
        RailItem(Icons.Outlined.Search, "Search", selected == Route.Search, TestTags.RAIL_SEARCH) { onSelect(Route.Search) }
        RailItem(Icons.Outlined.BookmarkBorder, "Saved", selected == Route.Saved, TestTags.RAIL_SAVED) { onSelect(Route.Saved) }
    }
}

@Composable
private fun RailItem(icon: ImageVector, label: String, selected: Boolean, tag: String, onClick: () -> Unit) {
    val c = Manual.colors
    Column(
        Modifier
            .padding(horizontal = 10.dp)
            .fillMaxWidth()
            .heightIn(min = 80.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(if (selected) c.surfaceHigh else c.surface)
            .selectable(selected = selected, role = Role.Tab, onClick = onClick)
            .testTag(tag),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Icon(icon, null, tint = if (selected) c.accent else c.onBgMuted, modifier = Modifier.size(24.dp))
        Text(label, style = ManualType.caption, color = if (selected) c.accent else c.onBgMuted)
    }
}
