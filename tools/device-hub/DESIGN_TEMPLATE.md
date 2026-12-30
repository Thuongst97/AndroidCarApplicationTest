# Design template for web tools

How to build a page that looks and works like UI Match and Device Hub. Give this file to a person or to a coding agent. The **UI kit** tab of the app shows every piece live.

## 1. Rules

1. **Neutral page, colourful content.** The page is light grey and white, with one white row on top for the name, the tabs and who is there. No large dark areas. Blue marks what can be pressed and what is chosen. Screens of devices are the only colourful thing, on a quiet light mat.
2. **Colour has one meaning.** Green is good, red is bad, amber is an error of the system, blue is chosen, running and progress.
3. **Never only a colour.** A status is always an icon and a word: `✓ PASS`, `✕ FAIL`.
4. **One primary button** on a page. It is blue and says what happens: "Run tests", not "OK".
5. **Everything on top.** Navigation is at the top, so wide car screens get the full width.
6. **Many by default.** Lists have search, filters and selection of many rows. Forms accept many devices, images and tests.
7. **Say why.** Something that cannot be chosen stays visible with its reason. A failed check says what to correct.
8. **Ask before damage.** Removing, wiping and stopping a flash open a dialog. Nothing else does.

## 2. Tokens

All in `src/styles/tokens.css`. No other file holds a colour, a font or a text size.

| Group | Values |
|---|---|
| Text sizes | 12, 13, **14 (normal)**, 16 (section), 24 (page title), 32 (big number) |
| Weights | 400 text, 500 controls and labels, 600 titles |
| Fonts | Be Vietnam Pro for text, IBM Plex Mono for file names, builds, serials and logs |
| Space | steps of 4: 4, 8, 12, 16, 20, 24, 32 |
| Corners | 6 tag, 8 button and field, 12 panel and card |
| Lines | 1px `--line` between things, `--line-strong` around controls. No shadows, except menus and dialogs. |
| Icons | 16 x 16 grid, 1.5 line, no fill (`src/ui/icons.tsx`) |

## 3. Four kinds of pages

Every tab is made of these four. Choose one before you write code.

**Overview**: `PageHead`, `Tiles`, then `Split` with what runs now on the left and what needs a look on the right.

![Overview](docs/images/overview.webp)

**List**: `PageHead tab` (the tab already shows the name, so the page does not repeat it) with one "New ..." button, `Tiles` when numbers help, then `Collection`.

![List](docs/images/devices.webp)

**New ...**: `PageHead`, then `Composer`: numbered sections on the left, summary and the primary button on the right. Type first, then the options of that type, then devices, then time.

![New test](docs/images/new-test.webp)

**Detail**: `PageHead` with a status, `Tiles`, all tasks (`Matrix` or `Items`), then the chosen task with `Facts` and `Log`.

![Test run](docs/images/test-run.webp)

## 4. Shared pieces (`src/ui`)

| Piece | Use it for |
|---|---|
| `PageHead`, `Panel`, `Stack`, `Row`, `Split` | layout of a page |
| `Cells`, `PanelFoot` | the panel of one thing that is running: facts side by side, a setting below |
| `Button`, `Segments`, `Menu`, `Dialog` | actions; `Segments` for 2 to 6 choices that exclude each other |
| `StatusPill`, `Online`, `Tag`, `Count`, `Progress`, `Steps` | state |
| `Tiles`, `Facts`, `Items`, `Notice`, `Empty` | information |
| `Collection` | every list: search, filters, cards or table, columns to show or hide, sorting, actions on many rows |
| `Form` | every form, from a list of fields |
| `Choices` | choose one type, or add many |
| `Composer` | every "New ..." page |
| `DevicePicker`, `Screen`, `DeviceCard` | devices |
| `Matrix`, `Week`, `Log` | tests x devices, the calendar, output |

## 5. Structure

```
public/config/   types and options, JSON, read when the page opens
src/core/        config, forms, schedule, router. No appearance.
src/api/         api.ts is the contract with the backend, mock.ts is the demo, hub.ts the server of hub/
src/ui/          shared pieces. The only place with HTML controls and class names.
src/modules/     one file per tab, made only from src/ui
src/locales/     words, one file per language
src/styles/      tokens.css, app.css
```

`npm test` fails when a page in `src/modules` has its own CSS, a raw `<button>`, `<input>` or `<table>`, an unknown class, or when a colour or font is outside `tokens.css`. That keeps all tabs the same. When a page needs something new, add it to `src/ui` and to the UI kit.

## 6. How to extend

**A test type.** Add an entry to `public/config/test-types.json` and reload. It then shows in New test, in New schedule, in the filters and in the reports.

```json
{
  "id": "audio-latency",
  "group": "performance",
  "label": { "vi": "Độ trễ âm thanh", "en": "Audio latency" },
  "description": { "vi": "Đo từ lúc chạm tới khi có tiếng", "en": "From touch to sound" },
  "icon": "gauge",
  "minutes": 4,
  "result": "metric",
  "unit": "ms",
  "deviceTypes": ["avn-wide"],
  "steps": ["Play", "Measure"],
  "fields": [
    { "id": "volume", "kind": "number", "label": "Volume", "default": 50, "min": 0, "max": 100, "unit": "%" }
  ]
}
```

`result` is `cases` (12/12), `score` (96.4%), `metric` (a number and its unit) or `exit` (exit code). Leave out `deviceTypes` when it runs on every device. The backend still has to know how to run the new type.

**A device type, image source, flash method.** The same, in `device-types.json`, `image-sources.json` and `flash-methods.json`. `flashMethods` of a device type says which methods it accepts. `multi` of a source names the field that holds one image per line. `"danger": true` on a field makes the confirmation red.

**Fields.** `kind` is `text`, `number`, `textarea`, `select`, `segments`, `multi`, `toggle`, `date` or `time`. All take `label`, `hint`, `default`, `required`. Also `pattern`, `min`, `max`, `step`, `unit`, `mono`, `"width": "full"`, and `"showIf": { "field": "suite", "is": "filter" }`.

**A mistake in a JSON file** stops the app with a message that names the file, the entry and the known values.

**A new kind of field.** Add one renderer to `fieldKinds` in `src/ui/fields.tsx`.

**A new tab.** Write a component in `src/modules`, add one line to `src/modules/index.tsx`, its name to `src/locales`, and `{ "module": "..." }` to `nav` in `app.json`.

**A language.** Copy `src/locales/en.ts`, add it to `src/locales/index.ts` and to `languages` in `app.json`. A missing word does not compile.

**A real backend.** Write a class that follows `src/api/api.ts`: `snapshot()` gives all data, `subscribe()` tells when it changed (WebSocket or server-sent events), and the other methods are commands. Then change one line in `src/main.tsx`. The pages do not change.

## 7. Words

- Short and plain: "Add device", "Stop flashing?".
- The button, the dialog and the page title use the same verb.
- Times are relative when that helps: "today 22:00", "Offline for 3 h".
- Empty lists say what is missing and give the button that adds it.

## 8. Before you hand over a page

- [ ] It is one of the four kinds of pages.
- [ ] `npm test` and `npm run build` pass.
- [ ] It works with 0, 1 and 100 rows, and at widths of 390, 1440 and 1920.
- [ ] Both languages fit, and Tab reaches everything.
- [ ] New shared pieces are in the UI kit.

## 9. Brief to copy

> Build the page **[name]** for [app]. Follow `tools/device-hub/DESIGN_TEMPLATE.md`. It is a **[overview / list / new / detail]** page. Use only pieces from `src/ui`, put types and options in `public/config`, and add no colours, fonts or CSS in the page. It must handle many [devices / images / tests] at once. Show me screenshots at 1440 and 390 wide, and the output of `npm test`.
