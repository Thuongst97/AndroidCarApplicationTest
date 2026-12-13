# Manual: UX spec

**Manual** is an in-car owner's guide for a luxury car. On the head unit, a driver or passenger can
look up a feature, follow a short step-by-step guide, and practise the gesture or control on a
simulator before trying it in the car. It is the sample app for the Figma → test-first → Compose
workflow (plan steps 2 and 3), so the spec ends with the test contract that the tests are written against.

**Figma:** https://www.figma.com/design/K5tY0ymejS7gSqbPCgGnpr (page *Manual*: 9 screens, components, prototype flow *Manual prototype*). Layer names in the screens are the test tags in §6.

Brand-neutral: the car, the features and the visual style are original and do not copy any real maker.

## 1. Target and constraints

| | |
|---|---|
| Device | Android head unit, **800×480 dp landscape** (same panel as Pi-Dash); emulator `wm size 800x480`, density 160 |
| Use | Mostly parked (guides, simulator). While driving: only Home and short guides, big targets |
| Touch targets | **≥ 64 dp** for every control (Pi-Dash rule) |
| Text | Body ≥ 18 sp, titles 28–34 sp, high contrast, no text under 14 sp |
| Theme | Night (default) and Day, same layout. Figma holds the Night theme as variables (the Starter plan allows one mode); Day values are in each variable's description and in §2 |
| Motion | ≤ 300 ms, ease-out; respects "remove animations" |

## 2. Visual language ("Graphite & Copper")

| Token | Night | Day | Use |
|---|---|---|---|
| `bg` | #0E0F12 | #F4F2EE | screen background |
| `surface` | #1A1C21 | #FFFFFF | cards, sheets |
| `surfaceHigh` | #24272E | #ECE8E1 | pressed, selected chip background |
| `onBg` | #F2EFEA | #16171A | primary text |
| `onBgMuted` | #A4A6AD | #5D6068 | secondary text |
| `accent` | #C98B5A (copper) | #A8683A | primary action, progress, selection |
| `success` | #6FBF8E | #2E8B57 | step done, simulator success |
| `outline` | #33363E | #D6D1C8 | dividers, card borders |

Type: Inter. Display 34/40 Semi Bold, Title 28/34 Semi Bold, Headline 22/28 Medium, Body 18/26 Regular,
Label 16/20 Medium. Radius 20 (cards), 32 (buttons/chips). Spacing grid 8.

## 3. Navigation

```
Home ──tap category──▶ Category ──tap feature──▶ Guide ──"Try it"──▶ Simulator
 │  ▲                     ▲                      │  ▲                  │
 │  └──── back / rail ────┴──────── back ────────┘  └────── done ──────┘
 └──tap search──▶ Search ──tap result──▶ Guide
Rail (left, always visible): Home · Search · Saved
```

Back (system back or the ‹ button) always goes one level up. The left rail is 96 dp wide.

## 4. Screens

### 4.1 Home
- **Header:** "Manual" title, car name "Aurelia GT" in muted text, Day/Night toggle (64 dp).
- **Featured carousel:** horizontal pager of 3 feature cards (image, title, one-line summary).
  *Swipe* left/right changes page; page dots under it; auto-advance is off (glanceability).
  Tap a card → its Guide.
- **Categories:** 6 tiles in a 3×2 grid: Driving Assist, Comfort, Lighting, Infotainment, Safety,
  Care & Service. Each tile: icon, name, "N guides". Tap → Category.

### 4.2 Category
- Title + back. **Filter chips** row (horizontal *scroll*): All, Basics, Advanced, Video.
- **Feature list** (vertical *scroll*, LazyColumn): card per feature with icon, title, summary,
  duration ("2 min"), level chip, bookmark icon. Selecting a chip filters the list.
  *Long-press* a card → toggles bookmark and shows a snackbar "Saved to Saved" with Undo.
- Empty filter → empty state "No guides for this filter" + "Show all" button.

### 4.3 Guide (step-by-step)
- Header: back, feature title, bookmark toggle.
- **Step pager:** one step per page (illustration left, text right). *Swipe* left = next,
  right = previous. Buttons "Previous" / "Next" (64 dp) do the same; "Next" becomes "Done" on the last step.
- **Progress:** "Step 2 of 4" + segmented bar in accent.
- "Try it" button (accent, visible when the feature has a simulator) → Simulator.
- Done → snackbar "Guide completed", the feature shows a check mark in Category.

### 4.4 Simulator (practise the control)
Three simulator types, one per featured feature:
- **Sunroof (swipe):** a touch-pad area. *Swipe down* opens, *swipe up* closes; the roof
  illustration animates to 0 / 50 / 100 %; status text "Sunroof open 100%".
- **Ambient light (drag):** colour wheel replaced by a hue **slider** (*drag*) + brightness slider;
  a preview strip shows the colour; value text "Copper · 70%".
- **Massage seat (tap + scroll):** program list (*scroll*) of 5 programs, intensity 1–3 segmented
  buttons, Start/Stop toggle with a running timer.
- Each simulator shows a goal ("Open the sunroof fully") and a success banner when it is reached.

### 4.5 Search
- Search field (auto-focus, IME), recent searches as chips, live results list (scroll).
- No results → "No guides match "xyz"".

### 4.6 Saved
- List of bookmarked guides (scroll); swipe-to-dismiss removes one (with Undo);
  empty state "Long-press a guide to save it".

## 5. Gesture summary

| Gesture | Where | Result |
|---|---|---|
| Tap | everywhere | navigate / toggle |
| Swipe horizontal | Home carousel, Guide pager | change page / step |
| Scroll vertical | Category, Search, Saved, Massage programs | browse |
| Scroll horizontal | Filter chips | reveal chips |
| Swipe vertical | Sunroof simulator pad | open / close |
| Drag | Ambient sliders | change value |
| Long-press | Category card | bookmark |
| Swipe to dismiss | Saved item | remove (Undo) |

## 6. Test contract (tags the Compose tests use)

Every interactive element gets a `Modifier.testTag`. Icon-only buttons also get a `contentDescription`.

| Screen | Tags |
|---|---|
| Rail | `rail`, `rail_home`, `rail_search`, `rail_saved` |
| Home | `home_screen`, `theme_toggle`, `featured_pager`, `featured_card_<id>`, `featured_dot_<n>`, `category_<id>` |
| Category | `category_screen`, `back`, `category_title`, `category_count`, `filter_chip_<all\|basics\|advanced\|video>`, `feature_list`, `feature_card_<id>`, `bookmark_<id>`, `empty_state`, `show_all`, `snackbar`, `snackbar_undo` |
| Guide | `guide_screen`, `step_pager`, `step_<n>`, `step_progress`, `prev_button`, `next_button`, `try_it_button`, `guide_bookmark` |
| Sunroof | `sim_sunroof`, `sunroof_pad`, `sunroof_status`, `sim_goal`, `sim_success` |
| Ambient | `sim_ambient`, `hue_slider`, `brightness_slider`, `ambient_preview`, `ambient_value` |
| Massage | `sim_massage`, `program_list`, `program_<id>`, `intensity_<1..3>`, `massage_toggle`, `massage_timer` |
| Search | `search_screen`, `search_field`, `recent_<n>`, `search_results`, `result_<id>`, `no_results` |
| Saved | `saved_screen`, `saved_list`, `saved_<id>`, `saved_empty` |

Sample data ids: categories `assist, comfort, lighting, infotainment, safety, care`; featured
features `sunroof, ambient, massage`.

## 7. Acceptance checks (become Compose tests in step 3)

1. Home shows 3 featured cards; swiping the pager moves the active dot; tapping a card opens its Guide.
2. Tapping a category opens it with the right title and feature count.
3. Selecting a filter chip shows only matching features; a filter with no match shows the empty state.
4. Long-press bookmarks a feature, the snackbar Undo removes it again; bookmarked guides appear in Saved.
5. Guide: swipe and Next/Previous change the step and the "Step n of N" text; last step shows Done.
6. Sunroof: swipe down on the pad → "Sunroof open 100%" and the success banner.
7. Ambient: dragging the hue slider changes `ambient_value`.
8. Massage: choose a program, intensity 3, Start → timer runs; Stop resets.
9. Search "light" lists Ambient light; "xyz" shows no results.
10. Every clickable node is ≥ 64×64 dp; every icon-only button has a content description.
11. Theme toggle switches Day/Night and the choice survives navigation.
