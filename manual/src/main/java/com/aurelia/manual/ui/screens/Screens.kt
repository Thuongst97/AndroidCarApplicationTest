package com.aurelia.manual.ui.screens

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.aurelia.manual.domain.Category
import com.aurelia.manual.domain.Feature
import com.aurelia.manual.domain.MassageProgram
import com.aurelia.manual.ui.TestTags

// PHASE 2 (contract): screen signatures with empty bodies. Each stub renders only its root tag, so the
// tests compile and fail on their assertions (red). Phase 4 replaces these bodies; signatures are the contract.

@Composable
private fun Stub(tag: String, modifier: Modifier) = Box(modifier.fillMaxSize().testTag(tag))

/** Home: header with theme toggle, featured carousel (swipe), 6 category tiles. */
@Composable
fun HomeScreen(
    categories: List<Category>,
    featured: List<Feature>,
    darkTheme: Boolean,
    onCategory: (String) -> Unit,
    onFeature: (String) -> Unit,
    onToggleTheme: () -> Unit,
    modifier: Modifier = Modifier,
) = Stub(TestTags.HOME_SCREEN, modifier)

/** Category: title + count, filter chips, feature list (scroll, long-press = bookmark with Undo snackbar). */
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
) = Stub(TestTags.CATEGORY_SCREEN, modifier)

/** Guide: step pager (swipe or Previous/Next), "Step n of N", Done on the last step, Try it when there is a simulator. */
@Composable
fun GuideScreen(
    feature: Feature,
    bookmarked: Boolean,
    onBack: () -> Unit,
    onToggleBookmark: () -> Unit,
    onTryIt: () -> Unit,
    onDone: () -> Unit,
    modifier: Modifier = Modifier,
) = Stub(TestTags.GUIDE_SCREEN, modifier)

/** Sunroof simulator: swipe down on the pad opens (100 %), swipe up closes (0 %). */
@Composable
fun SunroofSimulator(onBack: () -> Unit, modifier: Modifier = Modifier) = Stub(TestTags.SIM_SUNROOF, modifier)

/** Ambient light simulator: hue and brightness sliders, value text "Copper · 70%". */
@Composable
fun AmbientSimulator(onBack: () -> Unit, modifier: Modifier = Modifier) = Stub(TestTags.SIM_AMBIENT, modifier)

/** Massage simulator: program list, intensity 1-3, Start/Stop with an 8-minute countdown. */
@Composable
fun MassageSimulator(programs: List<MassageProgram>, onBack: () -> Unit, modifier: Modifier = Modifier) =
    Stub(TestTags.SIM_MASSAGE, modifier)

/** Search: field, recent chips, live results; "No guides match" when nothing matches. */
@Composable
fun SearchScreen(
    recent: List<String>,
    search: (String) -> List<Feature>,
    onResult: (String) -> Unit,
    modifier: Modifier = Modifier,
) = Stub(TestTags.SEARCH_SCREEN, modifier)

/** Saved: bookmarked guides, swipe to remove; empty state hint. */
@Composable
fun SavedScreen(
    features: List<Feature>,
    onOpen: (String) -> Unit,
    onRemove: (String) -> Unit,
    modifier: Modifier = Modifier,
) = Stub(TestTags.SAVED_SCREEN, modifier)
