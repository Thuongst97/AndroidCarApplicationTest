# How to use UI Match

There are two ways to work. Choose by who writes the UI code.

| You want to | Use | Who changes the code |
|---|---|---|
| Check a screen that already exists, and verify it | [The web app](#1-check-and-verify-with-the-web-app) | Nobody |
| Build a screen from Figma | [A coding agent with the `ui-match` skill](#2-build-a-screen-with-an-agent-full-workflow) | The agent |

Installation: [README](../README.md#install). This guide in Vietnamese: [GUIDE.vi.md](GUIDE.vi.md).

## 1. Check and verify with the web app

Start it on the PC that has the device, and open http://127.0.0.1:8000. **EN** at the bottom of the menu shows the pages in English.

```
ui-match serve
```

No device yet? **Open the sample** shows a finished report.

### Quick check with an image

Only for a first impression: it finds areas that differ, without names or measurements, and **cannot be verified**.

1. **Create project** with a name.
2. **Designs**, **Upload image**: the PNG that you exported from Figma.
3. Open the screen on the device. **Capture UI**, then capture.
4. **Run comparison**.

### Full check with Compose tests

The repository needs `ui-match/screens.yaml`, which says which Figma frame belongs to which composable
([format](../ui_match/skill/references/screens-yaml.md)).

1. **Create project**, then **Open a repository with Compose tests** and enter the folder of the repository.
2. **Designs**: paste the Figma token and the link of the file, check them, and sync the frames. This also generates the tags and the capture tests.
3. **Match elements**: check that each Figma layer is paired with the right element, enter your name and confirm. You do this once for each screen, and again only when elements are added or removed.

   ![Match elements](images/mapping.png)

4. **Run comparison**: choose *Compose tests in the repository*, tick *Rebuild the APK first*, choose the device and the screens, and run.
5. Open the report. Click a number in the image to see that difference.

   ![Report with two differences](images/report.png)

### Decide on each difference

| Button | Use it when | Next run |
|---|---|---|
| **Real bug** | The code is wrong | Still reported |
| **Accepted** | It differs, and that is fine | Not counted while the value stays the same |
| **False alarm** | The tool is wrong | Not reported, and counted in Settings |

**Accepted** and **False alarm** need your name and a reason.

- **PASS**: the score is at least 95% and no open difference is High.
- **FAIL**: the UI differs from the design.
- **ERROR**: it could not compare (build, device, wrong size). Fix the cause and run again.

### Verify

A PASS is not the end. A screen becomes **VERIFIED** in two steps:

1. **Final check by the tool.** **Run comparison**, tick **Verify** and run. In a terminal: `ui-match verify`. It builds clean, runs
   the screens again, checks that nobody edited the generated tests, the thresholds or the masks, and runs the
   existing tests of the app. This takes longer than a normal run.
2. **Approval by a person.** Open the report of that run, open the screen, compare both images, enter your name and press **Verify this screen**.

   ![The Verify button](images/verify.png)

The button only appears in the report of a verify run that passed. If it is missing, the page says why.
The name, the build of the device and the version of the design are saved. When the designer changes the frame and you sync again, the screen
becomes **CHANGED** and needs a new check.

## 2. Build a screen with an agent (full workflow)

The `ui-match` skill makes the agent do everything from the Figma link to the report: it reads Figma, writes the tests, implements the UI, runs the
tests on the device, and fixes what differs, for at most 3 rounds.

![Workflow](images/workflow.svg)

Once for each repository: `ui-match install-skill` ([options for each agent](../README.md#install-the-skill)). Then connect the device and ask:

> Use the ui-match skill. Build this screen from Figma: LINK_OF_THE_FRAME. The + button raises the temperature by 0.5 degrees, up to 30.

Say what the buttons do. Figma does not show that.

You have two things to do:

1. **Confirm once.** The agent stops before it writes UI code and sends the list of tests. Run `ui-match serve`, confirm the pairs on **Match elements**, and tell the agent to go on.
2. **Approve at the end.** The agent runs `ui-match verify`. You open the report and press **Verify**, as described above. The agent cannot do this for you.

To check an existing screen without code changes:

> Use the ui-match skill to check the screen climate_default against Figma. Do not change code.

## When something goes wrong

| What you see | What to do |
|---|---|
| Not sure what is missing | `ui-match doctor` lists it: device, token, Java, repository |
| ERROR: wrong size | The device must have the size of the frame in dp |
| ERROR: the APK is older than the code | Tick *Rebuild the APK first*, or add `--build` |
| Verify fails because of changed files | Restore the files from Git. If the change is right, confirm it on **Pipeline** or **Match elements** |
| Verify fails because an existing test fails | Fix the app or the test, then run Verify again |
| The clock or a map always differs | Draw a mask over it on **Match elements** |
