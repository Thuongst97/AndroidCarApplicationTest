package com.aurelia.manual.ui.screens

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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowForward
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material.icons.outlined.TouchApp
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import com.aurelia.manual.domain.Feature
import com.aurelia.manual.ui.TestTags
import com.aurelia.manual.ui.components.ManualButton
import com.aurelia.manual.ui.components.ManualIconButton
import com.aurelia.manual.ui.components.ScreenHeader
import com.aurelia.manual.ui.components.iconFor
import com.aurelia.manual.ui.theme.Manual
import com.aurelia.manual.ui.theme.ManualType
import kotlinx.coroutines.launch

/** Guide (Figma 03): step pager (swipe or Previous/Next), "Step n of N", Done on the last step, Try it when there is a simulator. */
@Composable
fun GuideScreen(
    feature: Feature,
    bookmarked: Boolean,
    onBack: () -> Unit,
    onToggleBookmark: () -> Unit,
    onTryIt: () -> Unit,
    onDone: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val c = Manual.colors
    val total = feature.steps.size
    val pager = rememberPagerState { total }
    val scope = rememberCoroutineScope()
    val page = pager.currentPage
    val last = page == total - 1

    Column(modifier.fillMaxSize().testTag(TestTags.GUIDE_SCREEN).padding(horizontal = 24.dp, vertical = 14.dp)) {
        ScreenHeader(
            title = feature.title,
            subtitle = feature.meta,
            onBack = onBack,
            trailing = {
                ManualIconButton(
                    icon = if (bookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
                    description = "Save guide",
                    state = if (bookmarked) "Saved" else "Not saved",
                    active = bookmarked,
                    onClick = onToggleBookmark,
                    modifier = Modifier.testTag(TestTags.GUIDE_BOOKMARK),
                )
            },
        )
        Spacer(Modifier.height(12.dp))
        HorizontalPager(pager, Modifier.fillMaxWidth().weight(1f).testTag(TestTags.STEP_PAGER), pageSpacing = 16.dp) { index ->
            val step = feature.steps[index]
            Row(
                Modifier.fillMaxSize().clip(RoundedCornerShape(20.dp)).background(c.surface).padding(20.dp).testTag(TestTags.step(index + 1)),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(Modifier.fillMaxHeight().width(160.dp).clip(RoundedCornerShape(16.dp)).background(c.surfaceHigh), contentAlignment = Alignment.Center) {
                    Icon(iconFor(feature.icon), null, tint = c.accent, modifier = Modifier.size(72.dp))
                }
                Spacer(Modifier.width(20.dp))
                Column(Modifier.weight(1f)) {
                    Text("${index + 1}. ${step.title}", style = ManualType.headline, color = c.onBg)
                    Spacer(Modifier.height(8.dp))
                    Text(step.body, style = ManualType.body, color = c.onBgMuted)
                }
            }
        }
        Spacer(Modifier.height(10.dp))
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Column(Modifier.weight(1f)) {
                Text("Step ${page + 1} of $total", style = ManualType.label, color = c.onBg, modifier = Modifier.testTag(TestTags.STEP_PROGRESS))
                Spacer(Modifier.height(6.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    repeat(total) { i ->
                        Box(Modifier.weight(1f).height(4.dp).clip(RoundedCornerShape(2.dp)).background(if (i <= page) c.accent else c.outline))
                    }
                }
            }
            if (feature.simulator != null) {
                ManualButton("Try it", onClick = onTryIt, icon = Icons.Outlined.TouchApp, modifier = Modifier.testTag(TestTags.TRY_IT_BUTTON))
            }
            ManualButton(
                "Previous",
                onClick = { scope.launch { pager.animateScrollToPage(page - 1) } },
                enabled = page > 0,
                modifier = Modifier.testTag(TestTags.PREV_BUTTON),
            )
            ManualButton(
                if (last) "Done" else "Next",
                onClick = { if (last) onDone() else scope.launch { pager.animateScrollToPage(page + 1) } },
                primary = true,
                icon = if (last) null else Icons.AutoMirrored.Outlined.ArrowForward,
                modifier = Modifier.testTag(TestTags.NEXT_BUTTON),
            )
        }
    }
}
