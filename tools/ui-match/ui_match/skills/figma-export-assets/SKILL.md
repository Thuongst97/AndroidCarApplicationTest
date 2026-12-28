---
name: figma-export-assets
description: Export the icons and pictures of the elements in a Figma design as SVG, Android vector drawables and PNG, and put them into an Android app. Use when a Compose screen needs its icons, illustrations or photos from Figma, or when the user asks to export or update images of design elements.
argument-hint: "[screen name] [element, optional]"
---

# UI Match: export icons and pictures from Figma

`ui-match assets` finds the icons and pictures on the screens that the repository has, and exports each of them once, however many screens
show it. Do not cut images out of the PNG of a screen, do not redraw an icon from memory, and do not take a similar one from an icon library.

Run commands from the root of the app's repository, with `UI_MATCH_LANG=en`. If `ui-match` is not found, use `ui-match\ui-match.bat`
(Windows) or `sh ui-match/ui-match.sh`. A screen that is not in `ui-match/screens.yaml` yet has to be taken first: skill `figma-to-compose`.

## 1. See what is there

`ui-match assets --screen <id> --list --json` (repeat `--screen`, or leave it out for all screens). Usually it costs no Figma call. Each asset has

- `kind`: `icon` (drawn shapes), `picture` (a photo or bitmap), `background` (a bitmap with other elements on top);
- `name`, for example `ic_seat_heat`, and `layer`, its name in Figma;
- `used_in`: the screens, with the position and size in dp. Match it with the spec or the PNG to know which element it is;
- `state`: `to_export`, or `same` when the repository has it already.

Before you export, look for it in the app: an icon that is there already is reused.

The whole popup or widget as one picture, with its texts: that is its test case, not an asset. Take it with `ui-match pick "<link>" "Roof popup=12:99"`
and use `ui-match/specs/<id>.png` and `<id>.json`. `ui-match assets --screen <id>` then gives the icons in it.

## 2. Export

`ui-match assets --screen <id> --json`, or `--only <name>` for single ones. Take all screens you work on in one command: icons cost one
Figma call together, pictures another one. A view-only account has about 20 a month. Backgrounds cost none.

Files go to `ui-match/assets/`. `put_in` names the resource folder:

| Files | Do |
|---|---|
| `.xml` and `.svg` | The `.xml` is an Android vector drawable. Copy it to `res/drawable/` |
| only `.svg` (`put_in` is null) | It has gradients, masks or effects. Ask the person to import it in Android Studio (Vector Asset), or export a PNG with `ui-match assets --only <name> --png` |
| `.png` | Copy it to the folder in `put_in`, such as `res/drawable-xhdpi/`. `--scale 1` is mdpi, `--scale 2` is xhdpi. Use the density of the head unit |
| `background` | The original bitmap, in `res/drawable-nodpi/`. Show it with the `ContentScale` that matches the PNG of the screen |

`state: failed` means that Figma could not draw the layer. Say so, do not make up a replacement.

## 3. Use it

- Follow the names and the folder the app already uses. Rename while copying, not inside `ui-match/assets/`: the tool finds its files by name.
- One colour that changes with the state or the theme: `Icon(painterResource(...), tint = ...)` with a theme colour. Several colours: `Image`, or `tint = Color.Unspecified`.
- Give it the size in dp from `used_in`, the generated tag when it has one, and a `contentDescription` that says what it does, or `null` when it is
  decoration.
- Then check the screen: `ui-match run --screen <id> --build --json`.

## 4. After the design changed

Run the same command again. It compares what the icons look like, not their node ids: only new and changed ones are exported, with `state: new`.
Replace the old file in `res/` when a new asset stands at the same place on the screen. Delete an old one only when nothing in the app uses it.
