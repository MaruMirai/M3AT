# Changelog: behind the scenes

Tools, scripts, autotests and notes, briefly and dated, beside `CHANGELOG.md` (which is for players).

- `workshop_i18n.py create`: a new Workshop item from a mod folder (private by default); M3AT Apparel uploaded with it, private, item 3852554704. The companion mod renamed M3AT Apparel (`marumirai.M3ATApparel`, folder `M3AT Apparel/`) (2026-12-07)
- `clothing_pack.py --cutout`/`--combo` and the `clothingcutout` autotest: pawns cut out of in-game pictures for M3AT Apparel's preview (2026-12-07)
- `packwear` autotest and the `M3AT_PACK_ON` launch setting (pack items on for a run) (2026-12-07)
- `autotest.sh` stops with "The game never started" when no new Player.log appears, instead of reporting the last run's results as this one's (a Steam dialog left unanswered had stalled every launch); `meleetiming` clears smoke sources and rock from the view, `M3AT_MELEE_WHY=1` (2026-12-07)
- `dev_notes/previews.md`: how the in-game preview pictures and cut-outs are made, and how to reuse it for M3AT's own preview (2026-12-08)
