# Report template

The moderator writes `ux-reviews/<run>/report.md` in this shape. Panelists return their
findings in the "Finding" shape below, without the number, verdict or "Likely place".

```markdown
# UX review: <quick | thorough>, <YYYY-MM-DD>

**Code reviewed:** branch `<branch>`, commit `<short sha> <subject>`
**Season loaded:** <from the page header>
**Personas:** <list> · **Panel:** <list>
**Evidence:** [evidence.md](evidence.md)

## Summary
Three to five sentences: what works, the biggest problems, and the one change that
would help the most personas.

## Tasks attempted
| Persona | Goal | Cold or informed | Result | Steps |
|---|---|---|---|---|
| Casual fan | Is my team in the wild-card race? | cold | succeeded / struggled / failed / not supported | 4 |

## Streamlit now
<findings, most severe first>

## Website later
<findings, most valuable first>

## Disagreements (thorough only)
Where panelists disagreed: each side in a sentence, and the moderator's view.

## Not reviewed
What the run couldn't cover and why (time, a blocked call, a page error).
```

## Finding

```markdown
### #<n> · <short title>
**Severity:** high | medium | low · **Effort:** S | M | L · **Found by:** <panelists>
**Persona and task:** <who, doing what> (evidence step <n>)
**What happened:** what the persona saw or did, concretely.
**Recommendation:** the change, specific enough to build or reject.
**Likely place:** `src/saber/app/<file>.py`, <function or section> (Streamlit now only)
**Your verdict:** ___
```

- **Severity:** high = a persona failed or was misled; medium = slowed down or
  confused; low = polish.
- **Effort:** S = an hour or less; M = a session; L = several sessions or a redesign.
  Website-later findings use the effort of the capability itself.
- Re-raising something in `decisions.md`? Add **Previously:** the old verdict, and
  what changed since.
