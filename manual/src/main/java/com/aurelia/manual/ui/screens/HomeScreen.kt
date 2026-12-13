package com.aurelia.manual.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowRight
import androidx.compose.material.icons.outlined.DarkMode
import androidx.compose.material.icons.outlined.LightMode
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.aurelia.manual.data.ManualCatalog
import com.aurelia.manual.domain.Category
import com.aurelia.manual.domain.Feature
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.components.ManualIconButton
import com.aurelia.manual.ui.components.iconFor
import com.aurelia.manual.ui.theme.Manual
import com.aurelia.manual.ui.theme.ManualDimens
import com.aurelia.manual.ui.theme.ManualType

/** Home (Figma 01): header with theme toggle, featured carousel (swipe), 6 category tiles. */
@Composable
fun HomeScreen(
    categories: List<Category>,
    featured: List<Feature>,
    darkTheme: Boolean,
    onCategory: (String) -> Unit,
    onFeature: (String) -> Unit,
    onToggleTheme: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val c = Manual.colors
    Column(modifier.fillMaxSize().testTag(TestTags.HOME_SCREEN).padding(start = 24.dp, end = 24.dp, top = 14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Manual", style = ManualType.display, color = c.onBg)
                Text("${ManualCatalog.CAR_NAME} · Owner's guide", style = ManualType.caption, color = c.onBgMuted)
            }
            ManualIconButton(
                icon = if (darkTheme) Icons.Outlined.DarkMode else Icons.Outlined.LightMode,
                description = "Day or night theme",
                state = if (darkTheme) "Night" else "Day",
                onClick = onToggleTheme,
                modifier = Modifier.testTag(TestTags.THEME_TOGGLE),
            )
        }
        Spacer(Modifier.height(17.dp))

        val pager = rememberPagerState { featured.size }
        HorizontalPager(pager, Modifier.fillMaxWidth().height(150.dp).testTag(TestTags.FEATURED_PAGER), pageSpacing = 16.dp) { page ->
            FeaturedCard(featured[page], onClick = { onFeature(featured[page].id) })
        }
        Row(Modifier.fillMaxWidth().padding(top = 9.dp, bottom = 10.dp), horizontalArrangement = Arrangement.Center) {
            repeat(featured.size) { i ->
                val active = pager.currentPage == i
                Box(
                    Modifier
                        .padding(horizontal = 3.dp)
                        .size(width = if (active) 18.dp else 6.dp, height = 6.dp)
                        .clip(CircleShape)
                        .background(if (active) c.accent else c.outline)
                        .semantics { selected = active }
                        .testTag(TestTags.featuredDot(i)),
                )
            }
        }

        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
            categories.chunked(3).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    row.forEach { category -> CategoryTile(category, { onCategory(category.id) }, Modifier.weight(1f)) }
                }
            }
        }
    }
}

@Composable
private fun FeaturedCard(feature: Feature, onClick: () -> Unit) {
    val c = Manual.colors
    val shape = RoundedCornerShape(ManualDimens.cardRadius)
    Box(
        Modifier
            .fillMaxSize()
            .clip(shape)
            .background(Brush.horizontalGradient(listOf(c.surfaceHigh, c.accent.copy(alpha = 0.45f))))
            .border(1.dp, c.outline, shape)
            .clickable(role = Role.Button, onClick = onClick)
            .testTag(TestTags.featuredCard(feature.id))
            .padding(horizontal = 28.dp, vertical = 20.dp),
    ) {
        Column(Modifier.fillMaxHeight().fillMaxWidth(0.75f), verticalArrangement = Arrangement.SpaceBetween) {
            Text("FEATURED", style = ManualType.caption, color = c.accent)
            Text(feature.title, style = ManualType.headline, color = c.onBg, maxLines = 1)
            Text(feature.summary, style = ManualType.caption, color = c.onBgMuted, maxLines = 1)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Open guide", style = ManualType.label, color = c.accent)
                Icon(Icons.AutoMirrored.Outlined.KeyboardArrowRight, null, tint = c.accent, modifier = Modifier.size(20.dp))
            }
        }
        Icon(iconFor(feature.icon), null, tint = c.accent.copy(alpha = 0.7f), modifier = Modifier.align(Alignment.CenterEnd).size(64.dp))
    }
}

@Composable
private fun CategoryTile(category: Category, onClick: () -> Unit, modifier: Modifier) {
    val c = Manual.colors
    val shape = RoundedCornerShape(16.dp)
    val count = ManualCatalog.featuresIn(category.id).size
    Row(
        modifier
            .height(88.dp)
            .clip(shape)
            .background(c.surface)
            .border(1.dp, c.outline, shape)
            .clickable(role = Role.Button, onClick = onClick)
            .testTag(TestTags.category(category.id))
            .padding(horizontal = 18.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(iconFor(category.icon), null, tint = c.accent, modifier = Modifier.size(26.dp))
        Spacer(Modifier.width(12.dp))
        Column {
            Text(category.name, style = ManualType.label, color = c.onBg, maxLines = 1)
            Text(if (count == 1) "1 guide" else "$count guides", style = ManualType.caption, color = c.onBgMuted)
        }
    }
}
