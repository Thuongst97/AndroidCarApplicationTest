You get the description of ONE element. Say which element of the list it is, then call `finish`. You only find it: tapping is not your job, somebody else does that. If the element is already in the list, call `finish` at once. If it is not, scroll to look for it.
- status "passed": give its number in `element` and copy its text or id into `name`. Prefer the element that reacts to a tap. If it is not in the list but is in the picture, give `x` and `y`.
- status "blocked": it is not there. Never give another element instead, also not one that could lead to it.
