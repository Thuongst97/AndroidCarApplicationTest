package com.aurelia.manual.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.History
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SwipeToDismissBox
import androidx.compose.material3.SwipeToDismissBoxValue
import androidx.compose.material3.Text
import androidx.compose.material3.rememberSwipeToDismissBoxState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.aurelia.manual.domain.Feature
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.components.ManualChip
import com.aurelia.manual.ui.components.ScreenHeader
import com.aurelia.manual.ui.components.iconFor
import com.aurelia.manual.ui.theme.Manual
import com.aurelia.manual.ui.theme.ManualDimens
import com.aurelia.manual.ui.theme.ManualType

/** Search (Figma 07): field, recent chips, live results; "No guides match" when nothing matches. */
@Composable
fun SearchScreen(
    recent: List<String>,
    search: (String) -> List<Feature>,
    onResult: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val c = Manual.colors
    var query by rememberSaveable { mutableStateOf("") }
    val results = search(query)

    Column(modifier.fillMaxSize().testTag(TestTags.SEARCH_SCREEN).padding(horizontal = 24.dp, vertical = 14.dp)) {
        ScreenHeader("Search", "Find a guide by name or task", onBack = null)
        Spacer(Modifier.height(10.dp))
        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            singleLine = true,
            placeholder = { Text("Search guides", style = ManualType.body) },
            leadingIcon = { Icon(Icons.Outlined.Search, null) },
            shape = RoundedCornerShape(ManualDimens.pillRadius),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = c.accent, unfocusedBorderColor = c.outline,
                focusedContainerColor = c.surface, unfocusedContainerColor = c.surface,
                focusedTextColor = c.onBg, unfocusedTextColor = c.onBg, cursorColor = c.accent,
            ),
            textStyle = ManualType.body,
            modifier = Modifier.fillMaxWidth().heightIn(min = ManualDimens.touch)
                .semantics { contentDescription = "Search guides" }
                .testTag(TestTags.SEARCH_FIELD),
        )
        Spacer(Modifier.height(10.dp))
        when {
            query.isBlank() -> {
                Text("Recent", style = ManualType.caption, color = c.onBgMuted)
                Spacer(Modifier.height(6.dp))
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    recent.forEachIndexed { i, text ->
                        ManualChip(text, selected = false, onClick = { query = text }, modifier = Modifier.testTag(TestTags.recent(i)))
                    }
                }
            }
            results.isEmpty() -> Text(
                "No guides match \"${query.trim()}\"",
                style = ManualType.headline, color = c.onBgMuted, textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().padding(top = 32.dp).testTag(TestTags.NO_RESULTS),
            )
            else -> LazyColumn(
                Modifier.fillMaxSize().testTag(TestTags.SEARCH_RESULTS),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                contentPadding = PaddingValues(bottom = 16.dp),
            ) {
                items(results, key = { it.id }) { f ->
                    GuideRow(f, onClick = { onResult(f.id) }, modifier = Modifier.testTag(TestTags.result(f.id)))
                }
            }
        }
    }
}

/** Saved (Figma 08): bookmarked guides, swipe left to remove; empty state hint. */
@Composable
fun SavedScreen(
    features: List<Feature>,
    onOpen: (String) -> Unit,
    onRemove: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val c = Manual.colors
    Column(modifier.fillMaxSize().testTag(TestTags.SAVED_SCREEN).padding(horizontal = 24.dp, vertical = 14.dp)) {
        ScreenHeader("Saved", if (features.isEmpty()) null else "${features.size} guides · swipe left to remove", onBack = null)
        Spacer(Modifier.height(10.dp))
        if (features.isEmpty()) {
            Column(Modifier.fillMaxWidth().padding(top = 48.dp).testTag(TestTags.SAVED_EMPTY), horizontalAlignment = Alignment.CenterHorizontally) {
                Icon(Icons.Outlined.BookmarkBorder, null, tint = c.accent, modifier = Modifier.size(48.dp))
                Spacer(Modifier.height(12.dp))
                Text("Long-press a guide to save it", style = ManualType.headline, color = c.onBgMuted)
            }
        } else {
            LazyColumn(
                Modifier.fillMaxSize().testTag(TestTags.SAVED_LIST),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                contentPadding = PaddingValues(bottom = 16.dp),
            ) {
                items(features, key = { it.id }) { f -> SavedItem(f, onOpen, onRemove) }
            }
        }
    }
}

@Composable
private fun SavedItem(feature: Feature, onOpen: (String) -> Unit, onRemove: (String) -> Unit) {
    val c = Manual.colors
    val state = rememberSwipeToDismissBoxState()
    LaunchedEffect(state.currentValue) {
        if (state.currentValue == SwipeToDismissBoxValue.EndToStart) onRemove(feature.id)
    }
    SwipeToDismissBox(
        state = state,
        enableDismissFromStartToEnd = false,
        backgroundContent = {
            Box(
                Modifier.fillMaxSize().clip(RoundedCornerShape(16.dp)).background(c.danger).padding(horizontal = 24.dp),
                contentAlignment = Alignment.CenterEnd,
            ) { Icon(Icons.Outlined.Delete, null, tint = c.onBg) }
        },
        modifier = Modifier.testTag(TestTags.saved(feature.id)),
    ) {
        GuideRow(feature, onClick = { onOpen(feature.id) })
    }
}

/** List row for a guide: icon, title, summary, meta. Used by Search results and Saved. */
@Composable
private fun GuideRow(feature: Feature, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val c = Manual.colors
    val shape = RoundedCornerShape(16.dp)
    Row(
        modifier.fillMaxWidth().heightIn(min = 76.dp).clip(shape).background(c.surface).border(1.dp, c.outline, shape)
            .clickable(role = Role.Button, onClick = onClick).padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(44.dp).clip(RoundedCornerShape(12.dp)).background(c.surfaceHigh), contentAlignment = Alignment.Center) {
            Icon(iconFor(feature.icon), null, tint = c.accent, modifier = Modifier.size(24.dp))
        }
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(feature.title, style = ManualType.label, color = c.onBg, maxLines = 1)
            Text(feature.summary, style = ManualType.caption, color = c.onBgMuted, maxLines = 1)
        }
        Text(feature.meta, style = ManualType.caption, color = c.accent)
    }
}
