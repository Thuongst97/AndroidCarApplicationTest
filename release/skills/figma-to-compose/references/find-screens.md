# From one link to test cases

A design of a car maker holds titles, version tables, notes, old versions and many screens in one place. You decide what is a screen.
Read Figma only with `ui-match pick`: it reads the design once and keeps it. An account that can only view the file gets about 20 calls a
month, so never search with a Figma MCP server, and use `--fresh` only when the design changed.

## 1. See what the design holds

`ui-match pick "<link>" --json`

- `screens`: frames with the shape of the display, in reading order, each with `name`, the `title` above it, its `path` in the design,
  `size` and the `texts` on it. `screen_id` is set when the repository already has it.
- `beside`: what lies next to the screens and has words on it: popups, but also notes, tables and headers.
- `parts`: small UI that is not in the other two lists: popups drawn on top of a screen (`on_screen` is that screen), found by their names, and
  drawings without words beside the screens, such as a dial or a widget.
- `display`: the size of a screen, guessed from the design. `sizes`: the most common sizes. When `display` is wrong, or the person told you
  the real display and the design is drawn smaller, run it again with `--size 1920x720` and keep that option in every later command.

## 2. Decide

Take:

- every frame of `screens` that shows the app, one for each state (default, off, error, pressed);
- popups and dialogs in `beside`: they have an action or a question on them, such as `OK`, `Cancel`, `Close the sunroof?`.
- from `parts`: a popup that is drawn on a screen, taken alone, next to the screen that shows it open; and widgets the person asked for.

What is clearly smaller than the display is tested alone, without a screen around it (`component: true` in `screens.yaml`): only that composable is
drawn, captured and compared. For a button or another small part that no list has, use the node id from its link in Figma ("Copy link to
selection"): any layer can be taken, `"Climate / Fan button=12:99"`. A popup in a frame called `Frame 12` is not in `parts`: look at the
pictures, or use `--find` with its text.

Leave out:

- covers, headers, version or history tables, flow charts, notes, colour and icon sheets;
- older versions of the same screen. The newest version is in the title, the path or the version table (`R2.3`, `R2.4`). Leave out what is marked
  as old, draft, deprecated or not used;
- exact copies of a screen that differ in nothing you can read;
- what the person excluded. When they asked for certain screens only, take just those.

Texts are not enough, or the design is a flat picture? `ui-match pick "<link>" --picture <node-id> --json` saves the picture of a frame: open it.
Each new picture costs one call, so take the large frame around several screens. `--find "seat heating"` searches names, titles and texts for free.
When a screen is only a part of a frame, its node is `<node-id>@x,y,w,h=1920x720`, in the units of the design, from the top left of the frame.

Unsure about a frame that looks like a screen: take it and say so. The person can remove it with one click, but does not see what you left out.

## 3. Name and take them

All in one command, because each command costs two or three calls:

`ui-match pick "<link>" "Seat / Heating=12:34" "Seat / Massage=12:56" "Media / Playing=12:78" --json`

- The part before `/` is the screen and becomes the composable (`SeatScreen`), the part after it is the state. States of one screen share the first part.
- Short English names from the title and the texts, also when the frame is called `Frame 1234`.
- More than 40 screens: work feature by feature, 40 in one command.

This writes the same files as `ui-match cases`. Go on with `todo` in SKILL.md.

## 4. Look at every picture yourself

A wrong picture gives false differences in every later run. The pictures are saved already, so this costs no Figma call. Open each
`ui-match/specs/<id>.png` and check:

- it shows one screen, or one popup, and nothing else: no title, version table, arrow, note or second screen;
- it is complete, with nothing cut off, and has the shape of the display (a popup or small part: only itself);
- it is the state that its name says, and the newest version.

Not right? Run `pick` again with the same name and the right node, the part of a frame (`<node-id>@x,y,w,h=1920x720`), or the popup alone, and
look again. Still not right after two tries: keep it, and name it first in the message to the person.

## 5. Hand over for review

Export the icons (`ui-match assets --json`) and open the review with `ui-match review --json`, as in step 4 of SKILL.md. Send this first:

One message: how many screens you took, one line each (name, title in the design), then what you left out and why, in groups, for example
"6 screens of R2.3, replaced by R2.4". Name the ones you were unsure of first. The person looks at each picture on the page **Test case**, approves
it, leaves a note, or removes it.

When a note says that a picture is the wrong screen, run `pick` again with the same name and another node. It refuses a screen that a person
approved: do not work around that.
