# Evidence

Results are from 25 November 2026. "Not done" means exactly that.

## Shown by software

| Check | Result |
| --- | --- |
| Tests on MySQL 8.4 and on TiDB 8.5 | 237 of 237 on each, run locally. GitHub Actions has not run yet |
| Every role against every action in [permissions.csv](permissions.csv), 22 x 3 | Pass |
| As the app's own database user: edit, delete, truncate, drop, alter or replace any of the 10 history tables | Refused, 60 of 60 |
| Raw SQL that breaks a rule: floor 7, duplicate serial, retired with no reason, resolved with no cause, impossible times, reset with no identity check | Refused |
| Four rules broken on purpose, to see whether the tests notice | 4 of 4 noticed |
| Random orders of ticket steps (Hypothesis) | No broken ticket found |
| Ten faults described in other words: the right fix comes first | At least 8 of 10 (words chosen by the developers) |
| Browser run through every role, 33 checks | Pass |
| Lighthouse accessibility, 11 pages | 100 on each |
| No sideways scrolling at 375 px, 7 pages | Pass |

## Needs people, not done

| Check | Target | Result |
| --- | --- | --- |
| Someone uninvolved finds the right fix | 8 of 10, 60 s each | Not done |
| Scenarios written by someone else and sealed until the build was finished | 9 of 10 | Not done |
| A stranger completes a task per role from the live link and notes alone | All 3 | Not done |
| A person logs a reset, then a fault | 30 s, 90 s | Not done |
| Someone new scores it against the marking criteria | | Not done |

### How to run the cold test

1. Pick someone who has not seen the app. Sign them in as `viewer`.
2. Read out one line at a time and start a timer. They must say the fix, not just find a page.
3. Write down the seconds and whether they were right. Do not help.

| # | Say this | Seconds | Right? |
| --- | --- | --- | --- |
| 1 | "The Wi-Fi connects but my machine has no IP" | | |
| 2 | "Nobody in the business lab can get an address" | | |
| 3 | "The library printer says it is jammed, it isn't" | | |
| 4 | "Nothing shows on the projector" | | |
| 5 | "My phone is on the Wi-Fi but nothing loads" | | |
| 6 | "This computer takes ages to start" | | |
| 7 | "It keeps asking for the Wi-Fi password" | | |
| 8 | "The whole campus is offline" | | |
| 9 | "What did main ICT do last time the internet went?" | | |
| 10 | "Has the Arts Lab access point failed before?" | | |

## Dropped

Checks against real campus logs, AnyDesk records and a physical count, because this is a learning project
that holds invented data only.
