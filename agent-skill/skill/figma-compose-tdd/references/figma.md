# Reading Figma efficiently

Figma MCP calls can be rationed (Starter/View seats get very few calls per month). Read once,
write down what you learned in UX_SPEC.md, and reuse it.

## Order of calls (one feature)

1. `whoami` only if access is in doubt.
2. `get_metadata` on the page or top frame: screen list, frame node ids, sizes, layer names.
3. `get_variable_defs` once: colour/type/spacing tokens → UX_SPEC §2 and the Compose theme.
4. `get_screenshot` per frame you will diff against (Phase 5) → save as `<doc>/figma/<nn-name>.png`
   at the device's dp size (1x). Do this in Phase 1 so Phase 5 needs no more calls.
5. `get_design_context` per screen only when implementing it (Phase 4), and only for screens whose
   layout is not obvious from the screenshot + metadata.
6. Prototype links (`get_interaction_context`, or the metadata's reactions) → UX_SPEC §3 navigation and §5 gestures.

If the Figma connector is not available, ask the owner for: frame PNG exports at 1x, the token
list, and the prototype flow; continue from those.

## Mapping Figma → spec

| Figma | UX_SPEC |
|---|---|
| Frames | §4 screens (one subsection each, with states) |
| Variables / styles | §2 tokens (both modes if present; else note where the other mode lives) |
| Layer names of interactive elements | §6 test tags (snake_case, `<name>_<id>` for list items) |
| Prototype connections | §3 navigation graph, §5 gestures (tap, swipe, drag, long-press) |
| Component variants (selected, disabled, error) | §4 states → §7 acceptance checks |
| Annotations / dev notes / comments | §7 acceptance checks, §8 open questions |

Ambiguities (missing states, unclear gestures, placeholder data) go to §8 and are asked before tests are written.
