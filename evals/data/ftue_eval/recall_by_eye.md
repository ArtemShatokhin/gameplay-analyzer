# Recall against reference_pf_day1_1.json, confirmed by eye (entry 98)

Option 1 = run 6 (economy, producer, level, monetization) + run 10 (game designer). Option 2 = run 5.
Candidates came from `recall_search.py` (scratchpad): each option's findings, in any role, inside the item's first-pass
section that match a search pattern. Each item was then decided by reading the findings.
found = a finding records the item; "error" = recorded with a wrong detail.

| Kind | Items | Option 1 | Option 2 |
|---|---|---|---|
| Levels completed (1-28) | 28 | 28 | 28 |
| Ads (interstitials) | 10 | 10 | 10 |
| NO ADS offers | 3 | 3 | 3 |
| Shop visits | 12 | 11 (no separate finding for the 1:13.5 visit) | 9 (24:33, 33:45, 41:17, 46:13, 50:49 and 65:37 appear only as a list of times inside #2266; missing 3:56, 6:52, 16:49) |
| Unlocks | 8 | 8 | 7 (the second Surprise Pig "New Feature" screen at 6:57 after the reload is not recorded) |
| Tutorials | 5 | 5 | 5 |
| Map tooltips | 5 | 4 (Pixel Pass L36 missing; Fire Quest read as "71, uncertain"; one monetization finding read Daily Rewards as L12, others L18, corrected at 6:50) | 3, 1 with an error (Fire Quest given as "Level 13", it is 71; the 1:12 Daily Rewards L18 tooltip is attributed to 6:50 only; Pixel Pass missing) |
| Dialogs | 5 | 5 | 4, 3 with an error (privacy consent placed at 0:28, it is at 0:11.5; the "Are you sure?" username confirmation is not recorded; both notification prompts have the right times but are put one level late, "after L15 and L16", it is L14 and L15) |
| **Total (excluding levels)** | **48** | **46** | **41 (4 with an error)** |

The two notification permission prompts (20:31 and 22:56) were missing from the reference. Both options found them; frames at 1233 and 1377 confirm them, so they were added to the reference in entry 98.

Notes
- Option 2's shop-visit list (#2266) gives the six later visits' times correctly in one finding. Whether that counts as recording each visit is a judgement; counted as found here.
- Option 1 records most events several times over (one finding per role, and often several per role), so finding an item in its output is easier for it. The cost of that is volume: 2,106 findings against 100.
