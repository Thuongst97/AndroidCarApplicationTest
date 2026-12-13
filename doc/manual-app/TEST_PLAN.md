# Manual app: test plan (step 3, phase 3)

103 Compose UI tests in `manual/src/androidTest/java/com/aurelia/manual/`. Written before the app
(test-first). First run on the 800×480 emulator against stub screens: **70 fail, 33 pass**. All 70
failures are `AssertionError` (missing node or wrong value): no compile errors, no crashes.

The 33 passing tests are expected on stubs: 32 generic contract checks that have nothing to check
yet on an empty screen (renders in dark/light, touch target, rotary), and
`featureWithoutSimulator_opened_hasNoTryIt` (a "must not exist" check). They become meaningful
once the screens have content.

## Behaviour tests (47) → acceptance checks in UX_SPEC §7

| Class | Test | §7 |
|---|---|---|
| HomeTest | home_opened_showsFirstFeaturedCardAndSixCategories | 1 |
| | featuredPager_swipedLeft_movesActiveDotToSecondCard | 1 |
| | featuredPager_swipedLeftThenRight_returnsToFirstCard | 1 |
| | featuredCard_tapped_opensItsGuide | 1 |
| | categoryTile_tapped_opensThatCategory | 2 |
| | themeToggle_tapped_switchesNightToDay | 11 |
| CategoryTest | category_opened_showsTitleAndGuideCount ("Lighting", "5 guides") | 2 |
| | basicsFilter_selected_showsOnlyBasicsGuides (ambient, welcome, interior) | 3 |
| | videoFilter_selected_showsOnlyGuidesWithVideo (night) | 3 |
| | filterWithNoMatch_selected_showsEmptyState (Care + Advanced) | 3 |
| | emptyState_showAllTapped_showsAllGuidesAgain | 3 |
| | featureCard_tapped_opensGuide | 2 |
| | featureCard_longPressed_bookmarksAndShowsSnackbar | 4 |
| | snackbarUndo_tapped_removesBookmarkAgain | 4 |
| | backButton_tapped_goesBack | nav |
| GuideTest | guide_opened_showsStepOneOfFourWithPreviousDisabled | 5 |
| | nextButton_tapped_showsStepTwo | 5 |
| | stepPager_swipedLeft_showsStepTwo | 5 |
| | previousButton_tappedAfterNext_returnsToStepOne | 5 |
| | lastStep_reached_nextBecomesDone | 5 |
| | doneButton_tapped_finishesGuide | 5 |
| | featureWithSimulator_tryItTapped_opensSimulator | 5 |
| | featureWithoutSimulator_opened_hasNoTryIt | 5 |
| | bookmarkButton_tapped_togglesBookmark | 4 |
| SimulatorTest | sunroof_opened_isClosedWithGoalAndNoSuccess ("Sunroof closed · 0%") | 6 |
| | sunroofPad_swipedDown_opensFullyAndShowsSuccess ("Sunroof open · 100%") | 6 |
| | sunroofPad_swipedUpAfterOpening_closesAgain | 6 |
| | ambient_opened_showsCopperAtSeventyPercent ("Copper · 70%") | 7 |
| | hueBar_tappedAtIceBlue_changesColourName (tap at 62 % → "Ice blue · 70%") | 7 |
| | brightness_setToForty_changesPercentage ("Copper · 40%") | 7 |
| | massage_opened_showsEightMinutesAndStart ("08:00", "Start") | 8 |
| | massage_programAndIntensityChosen_areSelected | 8 |
| | massage_started_timerCountsDown (3.5 s → "07:57", "Stop") | 8 |
| | massage_stopped_resetsTimer | 8 |
| SearchSavedTest | search_typedLight_listsAmbientLight | 9 |
| | search_typedNonsense_showsNoResults | 9 |
| | recentChip_tapped_searchesForIt | 9 |
| | searchResult_tapped_opensGuide | 9 |
| | saved_noBookmarks_showsEmptyHint | 4 |
| | saved_twoBookmarks_listsThemInOrder | 4 |
| | savedItem_tapped_opensGuide | 4 |
| | savedItem_swipedLeft_isRemoved | 4 |
| NavigationTest (whole app) | app_launched_startsOnHomeWithHomeRailSelected | nav |
| | homeToCategoryToGuide_backTwice_returnsHome | 1, 2 |
| | guideBookmarkedInCategory_openSaved_showsIt | 4 |
| | searchResult_tryIt_opensSunroofSimulator | 5, 6, 9 |
| | themeSwitchedToDay_afterNavigating_staysDay | 11 |

## Contract tests (8 screens × 7 = 56) → §6 and §7.10

`ScreenContractTests.kt`: Home, Category, Guide, Sunroof, Ambient, Massage, Search, Saved. Each runs
the 6 generic checks of `ScreenContractTest` (dark, light, max font 1.3×, labels on every
clickable, every clickable ≥ 64 dp, rotary reachable) plus `contract_showsRequiredTags` (the
screen's §6 tags are displayed).

## Conventions the implementation must follow (fixed by these tests)
- Theme toggle `stateDescription` = "Night" / "Day"; bookmarks = "Saved" / "Not saved".
- Featured dots and filter chips, rail items, programs and intensity use `selected` semantics.
- `featured_dot_<n>` and `recent_<n>` count from 0; `step_<n>` counts from 1.
- `next_button` shows "Next", and "Done" on the last step; `prev_button` is disabled on step 1.

## Lock
After review: `python scripts/test-lock.py lock --module manual --approved-by "<owner>"`.
