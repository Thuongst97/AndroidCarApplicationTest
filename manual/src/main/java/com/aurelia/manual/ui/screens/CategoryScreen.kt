package com.aurelia.manual.ui.screens

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material.icons.outlined.PlayCircle
import androidx.compose.material3.Icon
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.aurelia.manual.domain.Category
import com.aurelia.manual.domain.Feature
import com.aurelia.manual.domain.GuideFilter
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.components.ManualButton
import com.aurelia.manual.ui.components.ManualChip
import com.aurelia.manual.ui.components.ManualIconButton
import com.aurelia.manual.ui.components.ManualSnackbarHost
import com.aurelia.manual.ui.components.ScreenHeader
import com.aurelia.manual.ui.components.iconFor
import com.aurelia.manual.ui.theme.Manual
import com.aurelia.manual.ui.theme.ManualType
import kotlinx.coroutines.launch

/** Category (Figma 02): title + count, filter chips, feature list (scroll, long-press = bookmark with Undo snackbar). */
@Composable
fun CategoryScreen(
    category: Category,
    features: List<Feature>,
    bookmarks: List<String>,
    completed: Set<String>,
    onBack: () -> Unit,
    onFeature: (String) -> Unit,
    onToggleBookmark: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    var filter by rememberSaveable { mutableStateOf(GuideFilter.ALL) }
    val shown = features.filter(filter::matches)
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()

    fun toggleWithUndo(feature: Feature) {
        val adding = feature.id !in bookmarks
        onToggleBookmark(feature.id)
        scope.launch {
            snackbar.currentSnackbarData?.dismiss()
            val result = snackbar.showSnackbar(
                message = if (adding) "Saved to Saved" else "Removed from Saved",
                actionLabel = "Undo",
                duration = SnackbarDuration.Short,
            )
            if (result == SnackbarResult.ActionPerformed) onToggleBookmark(feature.id)
        }
    }

    Box(modifier.fillMaxSize().testTag(TestTags.CATEGORY_SCREEN)) {
        Column(Modifier.fillMaxSize().padding(start = 24.dp, end = 24.dp, top = 14.dp)) {
            ScreenHeader(
                title = category.name,
                subtitle = null,
                onBack = onBack,
                titleModifier = Modifier.testTag(TestTags.CATEGORY_TITLE),
                trailing = {
                    val n = features.size
                    Text(if (n == 1) "1 guide" else "$n guides", style = ManualType.label, color = Manual.colors.onBgMuted,
                        modifier = Modifier.testTag(TestTags.CATEGORY_COUNT))
                },
            )
            Row(
                Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(vertical = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                GuideFilter.entries.forEach { f ->
                    ManualChip(f.label, selected = f == filter, onClick = { filter = f }, modifier = Modifier.testTag(TestTags.filterChip(f.tag)))
                }
            }
            if (shown.isEmpty()) {
                Column(
                    Modifier.fillMaxWidth().padding(top = 32.dp).testTag(TestTags.EMPTY_STATE),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text("No guides for this filter", style = ManualType.headline, color = Manual.colors.onBg, textAlign = TextAlign.Center)
                    Spacer(Modifier.height(16.dp))
                    ManualButton("Show all", onClick = { filter = GuideFilter.ALL }, primary = true, modifier = Modifier.testTag(TestTags.SHOW_ALL))
                }
            } else {
                LazyColumn(
                    Modifier.fillMaxSize().testTag(TestTags.FEATURE_LIST),
                    contentPadding = PaddingValues(bottom = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    items(shown, key = { it.id }) { feature ->
                        FeatureCard(
                            feature = feature,
                            bookmarked = feature.id in bookmarks,
                            completed = feature.id in completed,
                            onClick = { onFeature(feature.id) },
                            onLongClick = { toggleWithUndo(feature) },
                            onBookmark = { toggleWithUndo(feature) },
                        )
                    }
                }
            }
        }
        ManualSnackbarHost(snackbar, Modifier.align(Alignment.BottomCenter))
    }
}


@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun FeatureCard(
    feature: Feature,
    bookmarked: Boolean,
    completed: Boolean,
    onClick: () -> Unit,
    onLongClick: () -> Unit,
    onBookmark: () -> Unit,
) {
    val c = Manual.colors
    val shape = RoundedCornerShape(16.dp)
    Row(
        Modifier
            .fillMaxWidth()
            .height(84.dp)
            .clip(shape)
            .background(c.surface)
            .border(1.dp, c.outline, shape)
            .combinedClickable(role = Role.Button, onLongClickLabel = "Save", onLongClick = onLongClick, onClick = onClick)
            .testTag(TestTags.featureCard(feature.id))
            .padding(start = 16.dp, end = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(48.dp).clip(RoundedCornerShape(12.dp)).background(c.surfaceHigh), contentAlignment = Alignment.Center) {
            Icon(iconFor(feature.icon), null, tint = c.accent, modifier = Modifier.size(26.dp))
        }
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(feature.title, style = ManualType.label, color = c.onBg, maxLines = 1)
                if (completed) {
                    Spacer(Modifier.width(6.dp))
                    Icon(Icons.Filled.CheckCircle, "Completed", tint = c.success, modifier = Modifier.size(18.dp))
                }
            }
            Text(feature.summary, style = ManualType.caption, color = c.onBgMuted, maxLines = 1)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(feature.meta, style = ManualType.caption, color = c.accent)
                if (feature.hasVideo) {
                    Spacer(Modifier.width(8.dp))
                    Icon(Icons.Outlined.PlayCircle, "Has video", tint = c.onBgMuted, modifier = Modifier.size(16.dp))
                }
            }
        }
        ManualIconButton(
            icon = if (bookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
            description = "Save ${feature.title}",
            state = if (bookmarked) "Saved" else "Not saved",
            active = bookmarked,
            onClick = onBookmark,
            modifier = Modifier.testTag(TestTags.bookmark(feature.id)),
        )
    }
}
