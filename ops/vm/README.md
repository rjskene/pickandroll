# ops/vm: the routine host

The six AUTOPILOT routines, the sign-in check and the pre-tip check as systemd user units on the droplet, run
as the `pickandroll` user with no sudo. `install.sh` puts everything in place; `docs/OPS.md`
is the runbook (bootstrap, the sign-in, the soak, cut-over, rollback).

| file | what |
|---|---|
| `pickandroll-api.service` | uvicorn on 127.0.0.1:8000, always up, Central clock |
| `pickandroll-xvfb.service` | the virtual display the routine browser runs on |
| `pickandroll-routine@.service` | one routine run: `scripts/routine.py <instance> $ROUTINE_FLAGS` |
| `pickandroll-routine@<name>.timer` | daily 05:00, morning 09:15, late 15:00, evening-build 21:00, evening-pass 22:40, monday Mon 06:00, signin 04:50, pretip every five minutes 09:00-20:55, tipcheck every five minutes 09:00-22:55, approve every minute 07:00-22:59 (Central; both refused with nothing due, #355, #560) |
| `pickandroll-routine@approve.service` | the template for the approvals (#565), started only while an approved request waits (`ConditionPathExists`) |
| `pickandroll-alert@.service`, `alert.sh` | a failed unit posted to ntfy and the ops issue |
| `pickandroll-watchdog.service/.timer`, `watchdog.sh` | 06:45: the daily marker, the API, the Mac copy's age |
| `install.sh` | the setup, the dashboard's build (`web/dist`, served by the API under `/app` for the tailnet); `--soak`, `--cutover`, `--stop` for the timers |
| `update.sh` | the guarded fast-forward after a merge: `main`, the dashboard rebuilt when `web/` changed, the API restarted when `src/` changed |
| `signin.sh`, `signin_browser.py` | the user's sign-in into the browser profile, driven from the Mac by `ops/mac/signin.sh`; the browser takes the profile's lock (`data/routine/browser.lock`, #355) and refuses while a routine holds it |
