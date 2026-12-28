# Encounter site markup

A page where Alex marks up a cut location (a plain top-down map) before it is built.

- `standin.py`: land-only site folder, for before a location has been cut.
- `pack.py`: site folder (see FORMAT.md in the project files) plus `plan.json` to the page's `data.json`.
- `index.html`: the page. Publish it as a private artifact with `data.json` beside it and the `db` capability.

Marks are saved one per document in the `marks` collection: `{id, site, kind, t, text, pts: [[x, y, z]]}`, game units,
same coordinates as the Commonwealth. Kinds: high, cover, path, enemy, event, area (a generic polygon), terrain, note.

A terrain mark also has `mode` (`raise`: add `height` metres; `flat`: level to `height` metres above the door), and
`slope`, the width in metres over which the change fades out beyond the polygon. 70 units = 1 m.

`plan.json` (what was mocked up from the marks): `{items: [{id, kind, pts, text, by: "claude" | "alex"}], bases, refs, remove}`.
`refs` and `bases` use the objects.json shapes (ids `p:N`), so the build applies them directly; `items` are the gameplay
content (enemies, events) and the reasons for it.

`data.json` and site folders hold game data: never commit them.
