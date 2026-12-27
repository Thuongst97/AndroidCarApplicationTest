# `ui-match/screens.yaml`

```yaml
project: climate
figma_file: AbC123                  # the part after /design/ in the Figma link
frame_unit: dp                      # px when the frame is drawn in pixels of the device
android:
  module: ":app"
  package: com.example.climate      # applicationId of the debug build
  theme: com.example.climate.ui.theme.ClimateTheme   # optional
  test_source: app/src/androidTest/java              # optional, this is the default
  unit_tests: [":app:testDebugUnitTest"]             # optional, verify runs them
  locale: vi-VN                     # optional, these three need Compose 1.7 or later:
  font_scale: 1.0                   # the picture no longer depends on the settings of the device
  night: true
screens:
  - id: climate_default             # letters, digits and _; also the name of the test
    figma_node: "12:345"            # node-id=12-345 in the link of the frame
    composable: com.example.climate.ui.ClimateScreen
    fixture: com.example.climate.Fixtures.default    # the argument of the composable
```

- **`fixture`** is a fixed value in the main or test sources. Fix the time and the data in it, so that every capture is the same.
- **`render`** instead of `fixture`, when the composable needs more than one argument: the full name of a
  `@Composable` function without parameters in the test sources that shows the screen.
- **`prepare`**: an extension function of `ComposeContentTestRule` that runs before the capture, for example to open a menu.
- **`component: true`** when the frame is one part of the UI, such as a button, a dialog or a popup, and not a whole screen.
  The test then shows only that composable, in an area of the size of the frame. `ui-match cases` sets it for Figma components
  and for frames clearly smaller than the screens. Every state (default, pressed, disabled) is a frame with its own entry:
  use `fixture` or `render` for the state, or `prepare` to press it. The width of the frame is the most a component can take;
  a component that is too tall is measured as it is. `background: "#101216"` is the color behind it, white by default.
- An open Compose `Dialog` or `Popup` is captured too, both on a screen (open it with `prepare`) and as a component.
- The device must have the size of the frame in dp, for example 800 × 480.
- The module needs `androidx.compose.ui:ui-test-junit4`, `androidx.test.ext:junit` and `androidx.test:runner` in
  `androidTestImplementation`, and `androidx.compose.ui:ui-test-manifest` in `debugImplementation`.

Layers named `#btn_temp_up` in Figma become the tag `btn_temp_up`. In a frame without any `#` layer, every
`snake_case` name is a tag. A frame with neither can only be compared by its texts: tell the person which layers need a name.

Commit `ui-match/` and the generated files.
