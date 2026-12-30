# __APP__: UX spec

<!-- Written by the agent in Phase 1 from the Figma file. Keep it short; the tests are written against §6 and §7. -->

**Figma:** <file URL> (page *<page>*, frames: <list with node ids>). Layer names of interactive
elements are the test tags in §6.

## 1. Target and constraints

| | |
|---|---|
| Device | <phone / tablet / head unit>, <width×height dp>, <orientation> |
| Touch targets | ≥ __MIN_TOUCH__ dp for every control |
| Text | <min sizes> |
| Theme | <Dark / Light / both> |
| Motion | <durations, reduced motion> |

## 2. Visual language (tokens from Figma variables)

| Token | Dark | Light | Use |
|---|---|---|---|
| `bg` | | | screen background |
| `onBg` | | | primary text |
| `accent` | | | primary action |

Type scale, radius, spacing grid.

## 3. Navigation

```
ScreenA ──tap x──▶ ScreenB ──"Next"──▶ ScreenC
```

Back behaviour, persistent chrome (tabs, rail).

## 4. Screens

### 4.1 <Screen>
Content, states (loading / empty / error / filled), data shown, actions.

## 5. Gestures

| Where | Gesture | Result |
|---|---|---|

## 6. Test contract (tags the Compose tests use)

Every interactive element gets a `Modifier.testTag`. Icon-only buttons also get a `contentDescription`.

| Screen | Tags |
|---|---|
| <Screen> | `<screen>_screen`, `title`, `item_<id>` |

Sample data ids: <ids the tests rely on>.

## 7. Acceptance checks (each becomes at least one Compose test)

1. <Given … when … then …>
2. Every clickable node is ≥ __MIN_TOUCH__ dp; every icon-only button has a content description.

## 8. Open questions for the owner

- <anything ambiguous in Figma; ask before writing tests>
