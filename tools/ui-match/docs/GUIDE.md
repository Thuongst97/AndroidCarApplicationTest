# How to use UI Match

There are two ways to work. Choose by who writes the UI code.

| You want to | Use | Who changes the code |
|---|---|---|
| Check a screen that already exists, and verify it | [The web app](#1-check-and-verify-with-the-web-app) | Nobody |
| Build a screen from Figma | [A coding agent with the `figma-to-compose` skill](#2-build-a-screen-with-an-agent-full-workflow) | The agent |

Installation: [README](../README.md#install). This guide in Vietnamese: [GUIDE.vi.md](GUIDE.vi.md).

When UI Match was installed with the setup in your app's repository, type `ui-match\ui-match.bat` (Windows) or `sh ui-match/ui-match.sh`
(macOS, Linux) in the root of that repository wherever this guide says `ui-match`.

**Match elements**, **Device** and **Settings** are in the menu **More**, at the right of the project's pages.

## The chat: one link, the agent does the rest

The first page is a chat. The other pages stay for whoever wants to do a step by hand: **Projects and reports** at the top.

1. Choose the folder of the app below the message, paste the Figma link and send it.
2. The agent reads the design, finds the screens, shows its plan, takes the pictures and makes the test cases. It asks for the Figma token when there is none.
3. Look at the pictures in the chat. All are selected: **Approve** takes them, **Needs changes** sends a note to the agent, **Remove selected** drops them. The page Test case shows the same.
4. The agent goes on by itself: it writes the tests, runs them and compares with Figma. It never writes the UI of the app.
   When something has no UI yet or differs, it lists the elements. Press **Copy for the coding agent**, give the text to the agent that writes your UI, then send “run the tests”.
5. Look at the report and press **Verify** there. Only a person does that.

**Flow of the agent** beside the chat shows live which step runs, which are done and which failed. A click on a step goes to its place in the chat.

### Ask me or Full access

Choose it below the message. With **Ask me**, the default, the agent stops so that you approve the pictures and test cases. With **Full access** the work goes from the link to the report without a stop. The agent approves the pictures and test cases itself
and ends with a last check. That check runs on this computer and needs no device. You only read the report and press **Verify**. Only a person can change the mode, at any time.

- The report says for each screen that the agent approved it, and warns about pictures that look wrong. Look at the Figma picture first: is it the screen that you want?
- The agent still cannot change thresholds or masks, accept a difference or press **Verify**.

### What the report proves

For each screen the report shows the picture from Figma, the picture of the app and both on top of each other with the differences in red. **Proof** below them opens:
where the picture comes from, who approved the test cases, how many values match, which behaviour cases passed, and what was **not** checked.

**UI to write**, in the report and in the chat, is the part for your coding agent: screens and elements that are absent or differ from Figma, and behaviour tests that fail.
**Missing tests** is the part of the UI Match agent. With an LLM it writes them by itself, or press **Let the agent write the tests**.

Write "run the tests" to compare again, or paste the link again after a change in Figma: only what changed is done. **Stop** ends the work at any time, **Undo** puts
back the files that the agent changed after your last message.

Free sentences and behaviour tests need a language model: fill in `ui-match/internal_llm.py` or press **Connect LLM** (GitHub Copilot, or an address in the style of OpenAI), see [CUSTOM_LLM.md](CUSTOM_LLM.md). Without one, the agent does everything except the behaviour tests, and
runs the screens that the app already has. Your own coding agent can still write the code with the skills below.

## Test cases from Figma first

There is no need for a UI yet. Each screen in Figma becomes a test case with its reference picture and the expected values of
every element.

1. Run `ui-match serve`, open http://127.0.0.1:8000/projects and press **Create project**.
2. Enter the folder of the repository and add the design with [the file of the plugin or links](#pick-the-screens-in-figma).
3. The **Test case** page opens: the list of test cases on the left, the reference picture of the chosen one on the right, and its details in a table below. A number in the picture is the same number in the table.

![Test case page](images/cases.png)

Each screen has two kinds of cases:

| Kind | Written by | Example |
|---|---|---|
| Appearance | UI Match, measured from Figma | The + button is at 400, 200 and 96 dp wide |
| Behaviour | The agent, see [part 2](#2-build-a-screen-with-an-agent-full-workflow) | Tap + and the temperature rises by 0.5 degrees |

Cases the agent guessed are marked **Guessed by the agent** and come first. The bar at the bottom is always there:
**Approve** or **Reject**. **Reject** asks what you want: **Send comment** for the agent, or **Delete** the test case. To decide for several screens at once, tick them in the list, or tick the box above them for all. After a comment the agent makes the changes and the screen waits for you again. The page moves on to the next screen.

Without a repository, choose **Look at a design, compare pictures** when you create the project, and give a name and the Figma link. You see the reference
pictures and the appearance cases.

In a terminal, run this inside the repository:

```
ui-match cases "https://www.figma.com/design/..." --all
```

### One link: the agent generates, you review

The least work for a large design with titles, version tables and many screens in one place. View access to the file is enough.

1. In the repository of the app, give the agent one link, of the page or large frame that holds the screens:

   > Use the figma-test-cases skill. Design: LINK. The display is 1920x720.

2. The agent reads the design once, leaves out titles, version tables, notes and old versions, and names and creates a test case for each screen and popup. It tells you what it took and what it left out.
3. The agent opens the page **Test case**. Look at each picture. Approve what is right. For a wrong screen, press **Reject** and send a comment: the agent chooses again. For one too many, press **Reject** and **Delete**. Several can be ticked and decided at once.

Reading the design and creating the test cases usually costs 3 Figma calls, and each picture the agent needs to look at one more. A View seat has at most 20 a month, so use the link of a page or large frame, not of the whole file.

### Pick the screens in Figma

To choose yourself, pick the screens in Figma: UI Match takes exactly those.

**The plugin UI Match Export**, when you have a Full or Dev seat and may edit the file. It needs no token.

1. Install it once: open **Plugin not installed yet?** on the page **Create project**, download it and unzip it. In the Figma desktop app, choose Plugins, Development, Import plugin from manifest, and pick `manifest.json`.
2. Open the design and run **UI Match Export**. Select the screens (Ctrl or Cmd + click selects a frame deep inside, Shift selects more) and press **Add**. Change names if you like. The list is still there the next time.
3. If the design is smaller than the display of the car, choose the size at **Real display of the car**. Screens of the same shape are brought to that size, popups and buttons stay as they are.
4. Press **Export** and drop the `.uimatch.json` file on **Create project**, or on **Designs**, tab **Figma plugin**. When the design changes, export again and drop the file on **Designs**.

**A link for each screen**, when you can only view the file. Right-click the frame, choose Copy link to selection, and paste one link per line. Each link is exactly one screen.

A terminal takes both: `ui-match cases avn.uimatch.json` or `ui-match cases "<link 1>" "<link 2>"`.

### Let UI Match find the screens

Paste one link, of the whole file or of a large frame.

**Many screens on one large frame.** A frame such as `2.1` often holds ten screens with notes and arrows around them. Each screen inside becomes
its own test case, and what is outside the screens is left out. The link of `2.1` takes only its screens. When you create a project, or on the page **Designs**, you see the picture
of the whole design with a blue frame around each screen that was found: click an item to add or remove it, also popups. The list below the picture has the same
choice and the names, and **Quick choice by size** (optional) takes every item of one size. In a terminal, `ui-match frames <link>`
shows what was found, and `--size 1920x720` says how large a screen is when the tool guessed wrong. A popup or button that you add is tested as a component. A screen that is only a pasted picture is compared as a picture, without measured elements.
Notes drawn on top of a screen, inside its
frame, still count as part of it: ignore them on **Match elements**.

**A sheet with a title, a version table and the screens in one item**, as car makers draw them: choose the real size of the display above the picture, then drag a
box around each screen. The box keeps the shape of the display and snaps to the edges of the screen, and the title above it becomes the name. The screen is
brought to the real size, so a design drawn at half size works too. Only what is inside the box is used. **Any size** is for a popup or a button. The box stays at its
place in the item: draw it again when the designer moves the screens.

With several apps in the repository, add `--module app`. These files are created:

| File | What it is |
|---|---|
| `ui-match/specs/<id>.png` | Reference picture from Figma |
| `ui-match/cases/<id>.md` | Test case: picture, steps, expected values |
| `ui-match/behaviour/<id>.yaml` | Behaviour cases, written by the agent |
| `...FigmaTest.kt` | Compose test that runs on the device |
| `...Screen.kt` | Empty screen so that the test compiles, only when the app has none |
| `ui-match/screens.yaml` | Which frame belongs to which composable |

Run it right away and the test gives FAIL, because the screen is empty. Once the UI is built, the same test gives PASS.
Frames named `Climate / Default` and `Climate / Off` are taken as two states of one screen.
A screen the app already has needs no review here, only the confirmation on **Match elements** as in part 1.

## 1. Check and verify with the web app

Start it on the PC that has the device, and open http://127.0.0.1:8000/projects. Choose **English** at the top right to see the pages in English.

```
ui-match serve
```

No device yet? **Open the sample** shows a finished report.

### Quick check with an image

Only for a first impression: it finds areas that differ, without names or measurements, and **cannot be verified**.

1. **Create project** with a name.
2. **Designs**, **Upload image**: the PNG that you exported from Figma.
3. Open the screen on the device. On the page **Device**, press **Capture**. The picture holds only the app that is open, without the status bar or other apps. If the app draws behind the status bar, that part stays in the picture. When **Settings** gives the size of the system bars, it is the whole screen.
4. **Run comparison**.

### Watch and control the device

The page **Device** shows the screen of the device live. Click to tap, drag to swipe, type on the keyboard, and use the buttons for Back,
Home and Recent apps.

![The page Device](images/device.png)

- **Choose the device** in the list at the top to see its screen. The coding agent uses the same one for its tests.
- **Device management** shows the details of every device and deletes one from the list. A deleted device stays away until you press **Add again**.
- **Smooth / Sharp**: Sharp sends the full size of the display, as many pictures per second as it shows. Smooth sends a smaller video, for slow devices and networks.
  The video comes over WebRTC (UDP). Where UDP is blocked, as in most containers, the page changes to a video over its WebSocket by itself after 2.5 seconds, and says
  **Live over WebSocket**. Only a browser that cannot play H.264 gets slow pictures.
- **While a test runs, control is locked**, so that nobody disturbs it. The live screen is also on the page of the run.
- **When a coding agent runs a test**, a bar at the top of every page says so and links to the run.
- **After a restart of the device**, the page connects again by itself.

### Full check with Compose tests

The repository needs `ui-match/screens.yaml`, which says which Figma frame belongs to which composable
([format](../ui_match/skills/figma-to-compose/references/screens-yaml.md)).

1. **Create project**, then enter the folder of the repository.
2. **Designs**: paste the Figma token and the link of the file, check them, choose the frames and press **Create test cases**. This also generates the tags and the capture tests.
3. **Match elements** (needed for Verify, and easier after the first run): check that each Figma layer is paired with the right element, enter your name and confirm. The boxes at the top of the table tick a whole column, and **Confirm all screens** accepts the suggested pairs of every screen that waits. You do this once for each screen, and again only when elements are added or removed.

   ![Match elements](images/mapping.png)

4. **Run comparison**: choose the screens and run. It works on this computer, without a device, and opens the UI on top of the Figma picture when it is done. Choose **On a device** to capture on a real one; UI Match then builds the APK again when the code has changed.
5. Open the report. Click a number in the image to see that difference.

   ![Report with the details of one difference](images/report.png)

   Numbers in the pictures: red is High, orange is Medium, grey is Low and green **PASS** means that the element passed
   every check. The buttons above the pictures show or hide each kind.

   **Details** next to a difference shows that part of both pictures and one on the other. **Hide device UI** switches
   the picture of the device off and on, the slider mixes the two, and red outlines go around what differs. The
   percentage is the part without red outlines. It is for reference and does not change the score.

   On a wide display such as 1920 × 720 the two pictures stand above each other, so that they stay large. **Left**,
   **Centre** and **Right** show one zone, + and − zoom, and you can drag the picture. Both pictures always show the same area.

### Buttons, icons and popups

- **Inside a screen**, every layer named `#tag` and every text is compared on its own: position, size, text and colors.
  An icon needs a name such as `#icon_sunroof` in Figma and the same `testTag` in the app. Without a name it is compared as part of the
  element around it, and not at all when that element is only a label with an icon, such as an item of a navigation bar.
- **An open popup or a pressed button** is another state of the screen: draw it as its own frame, such as `Home / Popup open`,
  and let `prepare` in `screens.yaml` open it. Compose `Dialog` and `Popup` are part of the picture.
- **One small part alone**: choose its frame on **Designs** and tick **Component**. The test shows only that part, at the size
  of the frame. The variants of a Figma component are in the list too, such as `Button / State=Pressed`.

### Without a device: Robolectric

This is how `ui-match run` and **Run comparison** work by default. The screens are drawn on this computer with Android's own drawing code and the real code of the
app. No device, no emulator, and nothing changes in the build files of the app.

![Where to run, on the page Run comparison](images/run.png)

- **The behaviour tests run too**: those that `ui-match/behaviour/<id>.yaml` names. One that does not pass makes the run FAIL.
- **The overlay opens by itself** when the run is done. `ui-match run --open` does the same from the terminal.
- After the first run, three screens take about 15 seconds. The first run downloads Android for Robolectric, so it needs a connection to Maven.
- The size is that of the last device you used, or of the design when there was none.
- It is not the device: fonts, settings and system bars of the maker are missing. A last check without a device is possible, and its report says so. Do one on the device before a release.
- For a run on the device: `ui-match run --on-device`, or `--device <serial>`.

### Decide on each difference

Differences that most likely have one cause are **one line**. Click it to see each of them. There are four kinds:

- **Off in the same way**: several elements are off by the same distance, mostly because of their container or a shared gap.
- **Texts that are all narrower or wider**: Figma and the app may use different fonts.
- **Texts that differ only in their numbers**: maybe sample data. If so, mark them as **Dynamic text** in **Match elements**.
- **No testTag**: the element is on the screen, but it cannot be measured.

This is only for reading. It does not change the score, or PASS and FAIL.

| Button | Use it when | Next run |
|---|---|---|
| **Real bug** | The code is wrong | Still reported |
| **Accepted** | It differs, and that is fine | Not counted while the value stays the same |
| **False alarm** | The tool is wrong | Not reported, and counted in Settings |

**Accepted** and **False alarm** need your name and a reason. Tick several differences, a group, or **Select all** to decide for all of them at once.

- **PASS** of a screen: the score is at least 95% and no open difference is High. A wrong icon or a wrong color is High, so the screen fails whatever its score.
- **PASS** of an element: its place, size, text, font size, color and corner radius are right, and its picture is at least 95% like Figma. When only
  the picture is less alike, that is a High difference for an icon, a picture or a color, and Medium for the font of a text. An icon is also compared alone, in shape and color, because it covers only a few percent of its button. Elements inside it are judged on their own. Both limits are in **Settings**.
- **A screen that passes can still have Medium and Low differences**, such as another font or a few dp. Read the whole list before you verify.
- **FAIL**: the UI differs from the design.
- **ERROR**: it could not compare (build, device, wrong size). Fix the cause and run again.

### For more exact results

- **The Figma picture must not be smaller than the screen of the device.** In a small one, similar icons and thin borders look the same. **Designs** warns about it: sync again for a sharper one.
- **Use the same font in Figma and in the app.** With another font, almost every text differs in width.
- **Every layer `#tag` in Figma needs the same `testTag` in the app.** Without it the element cannot be measured: a button with a text is reported as having no testTag, an icon as missing.
- **Differences of up to 2 dp are not reported.** Change this in **Settings**.

### Verify

A PASS is not the end. A screen becomes **VERIFIED** in two steps:

1. **Final check by the tool.** **Run comparison**, tick **Last check, for Verify** and run, on this computer or on a device. In a terminal: `ui-match verify`, or `ui-match verify --robolectric` without a device. It builds clean, runs
   the screens again, checks that nobody edited the generated tests, the thresholds or the masks, and runs the
   existing tests of the app, and checks that every approved behaviour case has a test that passes. This takes longer than a normal run.
2. **Approval by a person.** Open the report of that run, open the screen, compare both images, enter your name and press **Verify this screen**. **Verify all** in the report does it for every screen that passed.

   ![The Verify button](images/verify.png)

The button only appears in the report of a verify run that passed. If it is missing, the page says why.
The name, the build of the device and the version of the design are saved. When the designer changes the frame and you sync again, the screen
becomes **CHANGED** and needs a new check.

### A test machine for the team

UI Match and the devices are at one PC, and everyone else opens the web app in a browser.

1. On the test machine, run `ui-match serve`. It prints the address for other computers, such as `http://192.168.1.20:8000`.
2. On the page **Device**, open **Connect over the network** and enter its address, such as `192.168.1.50:5555`. This is the same as
   `adb connect`.
3. Open the address of step 1 on any other computer in the same network.

When Windows asks whether Python may use the network, allow it, also for public networks. If it no longer asks: **Windows Security**, **Firewall &
network protection**, **Allow an app through firewall**, and tick both columns for Python. Without that permission other computers cannot open the page.

**In a container or pod**, publish the port (`docker run -p 8000:8000 …`, or a Service) and start `ui-match serve --port 8000`. Any name or address works, also
behind a proxy or an ingress. The proxy must let WebSockets through. The container needs `adb` and must reach the device, for example with `adb connect 192.168.1.50:5555`.
A page that never loads means that the port is not published; the addresses that `serve` prints are those inside the container.

There is no password. Everyone on the network can control the device, start runs and approve. `ui-match serve --local` keeps the web app to its own computer.

## 2. Build a screen with an agent (full workflow)

The `figma-to-compose` skill makes the agent do everything from the Figma link to the report: it reads Figma, writes the tests, implements the UI, runs the
tests on this computer, and fixes what differs, for at most 3 rounds.

![Workflow](images/workflow.svg)

Once for each repository: `ui-match install-skill` ([options for each agent](../README.md#install-the-skill)). Then ask:

> Use the figma-to-compose skill. Build this screen from Figma: LINK_OF_THE_FRAME. The + button raises the temperature by 0.5 degrees, up to 30.

Say what the buttons do. Figma does not show that.

You have two things to do:

1. **Review the test cases once.** The agent exports the pictures of the screens and the icons from Figma, writes the behaviour cases and runs `ui-match review`: that opens the web app on the page **Test case** and waits. Approve, leave notes, or remove a screen you do not need. After notes the agent makes the changes and asks again. After the approval it writes the tests, implements and runs by itself, you do not need to write anything. When you take longer than about 30 minutes the agent stops: write "continue" after the review.
2. **Approve at the end.** Connect a device if you have one. The agent runs `ui-match verify`, without a device `ui-match verify --robolectric`. You open the report and press **Verify**, as described above. The agent cannot do this for you.

To check an existing screen without code changes:

> Use the figma-to-compose skill to check the screen climate_default against Figma. Do not change code.

## 3. When the design in Figma changes

> Use the figma-sync-design skill. The design in Figma has changed.

The agent runs `ui-match updates`, compares Figma with the version in use, and does only what is needed:

| Result | What to do |
|---|---|
| No change, or only a new node id | No code change |
| An element was added or removed, or a text changed | Change the tests and the UI |
| A size, position, colour, icon or picture changed | Change the UI |
| New frame | Write tests and implement |
| The frame is gone | You decide |

The page **Designs** shows the same with the button **Check Figma**. If the token also has `file_metadata:read`, UI Match asks for the version of the
file first. When it is the same, it stops there and spends no file read.

UI Match does not rely on node ids: a screen that was copied or drawn again gets a new id although it looks the same, and an edited screen can keep its id.

## 4. Export icons and pictures from Figma

> Use the figma-export-assets skill for the screen climate_default.

`ui-match assets --screen climate_default` finds the icons and pictures of the elements and exports them to `ui-match/assets/`: icons as SVG and Android
vector drawable, pictures as PNG. An icon on many screens is exported once. An icon with a gradient or a mask gets only the SVG, because the
vector drawable that UI Match writes does not support these.

**Popups, buttons, widgets (not a whole screen):** with the link of the whole design, the agent looks for popups itself. For one certain part, select it
in Figma, right-click, **Copy/Paste as**, **Copy link to selection**, and tell the agent:

> Use the figma-to-compose skill. Take only this popup: LINK.

UI Match keeps the picture and the measures of that part in `ui-match/specs/`, and captures and compares only that composable.

## When something goes wrong

| What you see | What to do |
|---|---|
| Not sure what is missing | `ui-match doctor` lists it: token, Java, repository, and a device, which is only needed for a check on the device |
| The live screen does not start | Read the reason on the page. If the device is offline, run `adb devices` on the PC that runs UI Match |
| ERROR: wrong size | The device must have the size of the frame in dp |
| Verify FAIL: a case is not approved or has no test | Approve it on the **Test case** page, or ask the agent to write its test |
| Verify fails because of changed files | Restore the files from Git. If the change is right, confirm it on **Pipeline** or **Match elements** |
| Verify fails because an existing test fails | Fix the app or the test, then run Verify again |
| The clock or a map always differs | Draw a mask over it on **Match elements** |
