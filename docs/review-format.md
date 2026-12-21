# `review` and `rules.json`

After you fix the edit in DaVinci, export your final timeline and compare:

```
editlikeme review my-edit/edited.drt final.drt --markers my-edit/markers.edl --out my-review
```

It prints a summary and writes `review.json`. Footage is compared by where it
comes from in the source files, so what moved only because of an earlier cut is
not reported.

## `review.json`

| Field | Meaning |
|---|---|
| `format`, `fps` | Version of this format (`1`) and the frame rate used. |
| `changes` | One entry per change: `kind`, `track`, `at` (seconds from the start of the timeline), `seconds`, `summary` and `important`. |
| `summary` | A count of the changes, then one line for each important one. |
| `markers` | Only with `--markers`: `at`, `note` and `changed_nearby` (a change within 2 s). |

`kind` is `removed`, `restored`, `cut_moved` (under 1.5 s), `silenced`,
`unsilenced`, or `transition_`, `title_`, `overlay_`, `sound_` followed by
`added`, `removed` or `changed`. `at` is a time in `edited.drt`, or in your
final timeline for what was added or brought back.

Markers are not stored in a readable form in a `.drt`, so marker changes in
your final version are not compared.

## Learning from the changes

The agent asks you why you made the important changes, and saves each answer as
a rule next to your style:

```
editlikeme remember "Keep the reaction after a KO" --why "it is the best part" --style my-style
```

This writes `rules.json` in the style folder:

```json
{"format": 1, "rules": [{"rule": "...", "why": "...", "added": "2026-01-31"}]}
```

`edit` prints the rules before it builds the timeline, and an agent should read
`rules.json` before writing the next `plan.json`. A rule saved again with the
same text replaces the old one.
