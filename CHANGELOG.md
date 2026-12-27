# Changelog

Historical notes from the original development copy. Version reports describe the builds tested at the time. Private captures, local test data and previous release packages are excluded.

[Back to the feature guide](README.md)

## 1.8.322 and recent updates

1.8.322 installed: source and packaged checks each passed 162 controller, 8 opening-break and 21 timer checks. All 696 embedded modules and 270 installed/archive files matched; settings were preserved. New live practice verification is underway.

Completed CPU-worker checks now take priority over starting another validation batch. A stranded checked pot also retains cushion-first and contact-angle comparisons inside the same deadline; no candidate skips ordinary physics validation.

Update 1.8.322 also preserves a bounded stronger-attack comparison when an early checked pot has no supported next shot. It retains the checked fallback and the original planning deadline.

App 1.8.322 breaks ties between equally rated opening breaks using a sampled-input next pot. The continuation is rechecked at the browser aim; legality, break sensitivity and pot count retain priority. Companion 0.10.57 is unchanged.

App 1.8.321 keeps a checked pot or safety available after a proven zero-power input cancellation, then regenerates and revalidates it within the original retry deadline. Practice startup now allows a minute for a newly loaded rack. Companion 0.10.57 remains current; no reload is needed.

Update 1.8.320 / companion 0.10.57: pairs measured aim and power with the confirmed requested pointer position. A recorded held-pointer disturbance permits one bounded resend of the same point before cancellation; power limits and fresh physics approval remain unchanged. Live recovery verification follows extension reload.

Update 1.8.319 / companion 0.10.56: background control enforces a tighter 0.0002-radian aim limit. Planning uses it only when fresh measurements advertise that exact capability. Older companions and manual advice keep their previous margins. Coupled kick refinements recover a checked attainable final-eight pot in a saved defensive position. Live verification of this new capability follows extension reload.

Update 1.8.318: ordinary pot routes and measured pocket-jaw proposals share early search slots, preventing speculative directions from crowding out a simple pot. All candidates still require the same independent outcome and attainable-input checks.

Update 1.8.317: automatic shot planning samples its enforced measured input limits while manual advice retains the wider guide margins. Next-shot probes reuse directions only after independent checks on each new predicted position, and include higher-power follow-ups. Actual measured inputs still need fresh release approval.

Update 1.8.266: resumes queued defensive candidates after attack search, including completed parallel checks, without extending the turn deadline. All 36 source and packaged checks pass. Companion 0.10.43 / host 0.21 adds a practice-only placement transaction; automatic relocation remains disabled pending live verification. Existing shooting remains compatible with companion 0.10.42.

Update 1.8.265: shot proposals cover separated powers before repeated spin variants; effectively tied checked shots prefer simpler spin. Unfinished contingency checks no longer receive a zero-risk advantage, and emergency contacts retain the strategic attempts that preceded them. All 34 source and packaged checks pass. Companion 0.10.42 remains compatible.

Update 1.8.264: continuation shortlists retain different bank routes, opponent pot probes include all seven possible targets, and saved decisions explain why a fallback was selected. All 32 source and packaged checks passed. Existing turn deadlines and physics checks remain unchanged; live strategy validation is ongoing.

Update 1.8.263: validation workers reuse their physics helpers, compare independent powers sooner, and resume queued attacks after contact search. Four retained safety positions now yield checked attacks within the normal search allowance. Thirty source and packaged checks pass; this is offline coverage evidence, not a measured win-rate improvement. Companion 0.10.42 remains compatible.

Update 1.8.262: weak-safety validation no longer reserves time for a contact search that already ran. The retained red-3 safety now yields a checked attainable cushion-first 6-to-bottom-right pot at 60%, with a geometric next shot. Outcome tolerances and the turn deadline are unchanged.

Update 1.8.261: once a checked safety exists, examine remaining pots and independent power settings before repeating failed-input repairs. Opponent endgame searches now include two-cushion banks and higher power. The retained losing London position instead selects a checked, attainable 10-to-top-left pot at 35%. Companion 0.10.42 remains compatible.

Update 1.8.260: online shot selection can use up to 11 seconds, matching the verified practice window while preserving the original turn deadline and input reserve. A saved London safety position now finds a checked pot with the longer search. See BACKGROUND_LONDON_VERIFICATION.md for the completed 10-shot online win and verification limits.

Update 1.8.259: held-input rechecks measure when the revised input arrived, so a slow turn-indicator read cannot falsely expire an on-time power normalization. Turn authorization and new physics approval remain required. A rejected recheck can use the existing bounded retry only after verified zero-power cancellation and no launch.

Update 1.8.258: background London, Sydney and Moscow startup now accepts the compatible 0.10.41–0.10.42 companions. Stale or unknown releases still fail before an entry is reserved. A source check compares the shipped extension manifest with the supported-build list.

Update 1.8.257: practice strategy can use up to 11 seconds to find stronger shots, clipped by the original turn clock. Recovery and input reserves remain unchanged. Companion 0.10.42 / host 0.20 remain current; no extension reload is required for this app update.

Apps 1.8.256–257 with companion 0.10.42 completed three consecutive practice games from break through the 8, making 92 confirmed shots. The installed 1.8.257 finished its game in 25 shots with all observed turns under 22 seconds. See [the verification report](BACKGROUND_PRACTICE_VERIFICATION.md) for coverage, strategy results and remaining limits.

Update 1.8.256: starting background practice from Game Over waits for the new live rack before binding the companion session.

Update 1.8.255 / companion0.10.41 / host0.20: Background practice defaults to **Finish current game** instead of stopping after a fixed shot count. Stop/Escape remain available, and shorter 1-30 shot batches are optional. Companion cancellation checks for measured zero before moving the cue. Full-game reliability validation remains in progress.

Update 1.8.245 / companion0.10.38 / host0.20: native and background share held-input recheck policy; delayed geometry gets bounded fresh-read recovery; confirmed zero-power cancellation no longer ends the entire match.

Update 1.8.244 / companion0.10.37 / host0.19: carry measured decimal spin approval through the local host; fresh physics approval and exact measured-input checks remain required.

App1.8.243 / companion0.10.37 / host0.18: background spin readback and selected cue levels now follow native policy. Actual measured spin is simulated before release. See CONTROLLER_PARITY.md for tested agreement and remaining differences.

1.8.242 retries confirmed preparation-only stops within the existing turn deadline and fixes automatic review of nested city sessions. Companion0.10.36 is unchanged.

1.8.241 fixes a heartbeat expiring between lobby polling and entry publication. Fees are reserved only after final preflight; ambiguous clicks remain reserved. Companion0.10.36 is unchanged.

## 1.8.240: online rule and startup recovery

Background startup ignores completed old racks. City navigation waits through brief pre-input geometry gaps without reserving another entry. Authenticated London/Sydney no-call rules and Moscow ordinary-shot sentinels no longer block shots; Moscow still confirms the8-ball pocket. Use companion0.10.36 / host0.17.

## 1.8.239: background-only session reliability

Background city sessions no longer invoke native foreground recovery. Completing a background review on a freshly opened app no longer assumes that a native batch folder exists.

## 1.8.238: background Sydney and Moscow

Background city sessions now support London, Sydney and Moscow with separate durable loss budgets. Moscow chooses a checked shot before its one-time pocket call, then confirms the pocket and live cue before reusing that plan. No hidden cue reading can authorize a release. Companion0.10.35 / host0.16 also keep exact recording connected when a replaceable heartbeat arrives late.

## 1.8.237 and earlier · Lucky Shot and planner changes

The app calculates a separate center-spin route for the gold scoring ball when fresh engine measurements match the visible balls and target. Green shows suggested aim, red current aim, gold the object path, and cyan the cue path. Live measured power and aim feedback appear below the table. Advice includes sampled input margins and is an estimate, not a guaranteed reward.

**Play this Lucky Shot** explicitly starts one native-mouse attempt: center spin, align, pull, and recheck actual inputs before release. It does not purchase an attempt, enter another mode, or retry a released shot. **STOP Lucky Shot** or Escape cancels a held pull at measured zero. Background Lucky Shot input and nonzero-spin advice are not enabled.

Background practice now defaults to **Best shot — pot, position & defense**.
It uses the match planner's parallel candidate search, with attainable spin
settings and a second outcome check at the actual aiming pixel. The current
ordinary practice rack can run while you use another desktop window. Chrome
must remain open and unminimized. Start remains explicit; Stop or Escape
cancels control. Center-spin and combined-spin test modes remain available.

Near-cushion aiming no longer subtracts the ball radius twice. A candidate
without a clear input point is rejected so another candidate can be searched.
The measured pull still needs its own successful prediction before release.
Contact experiments are labelled separately from checked pots and defenses.

Companion **0.10.34** and local host **0.15** add explicit background London
sessions. In **Play a city automatically**, choose London, set the loss limit,
and enable **Background control**. Chrome must stay open and unminimized on
the selected game tab. Entry, aim, spin and power use tab-local input; Player 1
ownership and actual held inputs are checked again before release. Escape or
Stop cancels control. The separate foreground controller remains available.

Background London saves its entry/result budget across app restarts. An
unresolved entry stays reserved until a recognized result or lobby return;
restarting never restores the original allowance. Recorded background shots
use the independent launch, physics, position and defense review. Offline
checks pass; complete online operation and improved win rate still need live
validation. Background called-pocket cities remain disabled.

The city menu lists all 22 non-hidden destinations assigned to selectors in
the published web configuration, including special modes. It shows rule
summaries and distinguishes fixed entry fees from all-in or selected stakes.
Only London, Sydney and Moscow currently support automatic entry. Other
entries are marked **not ready**, with Start disabled; their presence in the
catalogue does not enable spending. Account availability may differ from the
configuration, and active match rules still come from the live companion.

Earlier shot-search changes:

Shot search now distributes contact cuts and powers more evenly. Once a
checked fallback exists, it also compares one- and two-cushion cue kicks
within the same turn budget. Kick advice verifies the first ball, required
post-contact rail or pocket, scratch/early-eight rules and the cue's cushion
count across the normal power and aim samples. A nominal kick pot that fails
those checks is rejected. The guide identifies cue kicks separately from
object-ball banks. Defensive cover search can use the eight as a blocker
without making it a legal first target prematurely.

Companion0.10.19 and host0.9 are unchanged for this app update.

The timer reader accepts a partially cue-covered inactive avatar while still
requiring a fresh active timer. Match-end cleanup uses Companion 0.10.19 and
local host 0.9 to confirm that both the game manager and table exited their
scene; retained ball objects or missing controls alone do not prove an exit.
After upgrading the companion, reload the extension and select **Start on this
game tab**. Permissions are unchanged. Older companions keep their existing
behavior but cannot provide the new scene-exit confirmation.

Automated strategy can search for up to ten seconds when preparation time
allows. Late starts, cue placement and retries reduce that allowance using
the same cumulative turn clock; the aiming/spin/power reserve is unchanged.
The status displays the actual search allowance. One second remains reserved
for a checked contact fallback within the worker's allotted time.

Reply and continuation searches cover different balls and pockets before
repeating similar rays. Centered power alternatives precede spin variants.
Safety proposals retain other powers and targets for full outcome checks.
Promising pot-and-open candidates reach the full checks earlier; only sampled
legal pots with retained next-shot opportunities earn breakout credit.
The connected companion saves both players' shot measurements locally; these
records support reviewed regressions, not automatic imitation of an opponent.

Online matches have no shot-count or batch-duration limit. The app continues
through our turns until the match ends or you stop it, with the usual fresh
turn and input checks. **Maximum practice shots** applies only to practice and
is disabled in online mode; switching modes preserves the practice selection.

Use **Practice testing → Ready for next match — Player 1 only** before entering
an online match. The app watches for the next intact rack, aligns and scans it,
then uses the normal timer and shot checks for our break and following turns.
The request expires after three minutes and is consumed by one match. It never
clicks an entry button. Escape cancels. No per-shot assistant command is needed.

Online shot reviews compare saved stops using the verified engine coordinate
format. Raw endpoint differences are retained in the report. This avoids calling
the game's coordinate truncation a physics error; altered motion or unexplained
stops still fail, and screen alignment remains a separate check.

An explicit current-match request can wait through a moving break until its
fresh stationary map is ready. Two complete empty ball rows identify an open
table even after the break pots balls, avoiding a wait for an unassigned group.
Covered or incomplete rows remain unknown; ordinary turn and shot checks apply.

Pointer cancellation now uses fresh game power feedback to remove residual
power before releasing. An unchanged prepared shot can resume without repeating
its search, within the existing turn deadline. Defensive search explores both
cut directions and different power/spin inputs earlier.

The timer reader recognizes a complete gray inactive avatar frame beside a
bright active timer, including after the bottom progress has emptied. Recorded
regressions cover this Sydney missed-turn failure. Two subsequent Sydney games
completed with wins and20 checked releases. The newer open-table startup fix
and residual-power pointer correction still need their specific live checks.

Lucky Shot has a separate visual recognition mode for its black table, cue,
object balls and concentric scoring target. Automatic and manual scans support
sparse and multiple-object layouts, avoid player-timer waits, and exclude the
hollow aim marker and target artwork from ball counting. Recognition does not
claim validated Lucky Shot stopping-power/spin advice or automatic play.

Timer detection recognizes the outer frame independently of the avatar picture.
Black, white, green, flat and textured portraits preserve the same turn reading.
Hidden or dim timer frames and conflicting timers still pause automatic input.

Live decimal spin readback now matches the intended HUD setting. A tiny
power normalization during a held pull is re-simulated within the existing
release deadline instead of needlessly discarding the shot. Final input,
geometry and physics checks still run before release.

Real-match timer detection now accepts visible cartoon/photo avatars, retaining
the green-border ownership check independently of the picture inside. An unreadable
timer pauses input without applying practice's 45-second disarm timeout; fresh
ownership is still required, and a terminal eight ends the current-match controller.

Unfamiliar rail artwork can now fall back to alignment from independently measured
ball bodies and the companion's explicit numbered map. The fallback requires a
stationary, well-spread constellation, rejects inconsistent occupancy, and keeps
the existing rail method first. It does not yet establish support for every skin,
compact starting rack or screen size. Raw renderer coordinates remain diagnostic.

Practice now waits briefly when Windows still reports the previous mouse position after a move, then checks fresh game input before continuing. Unexpected movement still resets and retries.

The turn reader can keep recognizing a clear active timer when the cue stick
crosses part of the other avatar. Covered or dimmed avatars still pause input;
a fresh visible timer is required before shooting.

Fine aim, power and spin input now target the center of the requested screen
pixel to avoid Windows coordinate rounding into a neighboring pixel. The
measured game-input and final shot checks remain in place.

When a pot is already checked, spare planning time can test nearby power and
aim settings for a better leave or lower miss risk. The original shot stays
available unless a replacement passes the full checks and ranks better.
The six-second planning limit and input tolerances are unchanged.

The planner can reject unstable candidates earlier using fast hints confirmed
by reference physics. Every recommended shot still receives the full power,
spin, aim and position checks, within the existing planning time limit.

Practice checks for even a one-pixel pointer change before pressing or
finishing a spin click. A shifted click uses the bounded retry path before
continuing. Normal aim movement and final release checks stay unchanged.

Practice can reuse a prepared shot after a pointer interruption when the
board and player still match, avoiding another full search. It resets any
held pull to measured zero and prepares spin/aim again before checking release.
Reuse is limited to two retries within 30 seconds. Changed shots are replanned.

After checking an early defensive fallback, the planner compares remaining
shot options by their possible merit. This can reach a better power/spin leave
sooner, within the same time limit. A stronger safety still takes priority.
Completed pull cancellation now clears the old waiting message.

Practice waits briefly for complete canvas measurements before checking a held
shot. A temporary missing reading cannot authorize a release or be mistaken
for a confirmed window change. Final input/physics checks remain required.

Practice records the actual button-down and button-up positions for spin clicks.
An unconfirmed spin mismatch at zero power discards the trial and replans,
with bounded retries and the same final shot checks.

Practice takes a new uncached power/aim/spin reading before releasing a checked
shot and resets if the pointer has moved, even slightly. The spin-control fit
also handles an oblique cue across its edge. A small spin-click mismatch can
uncover the control once more before its existing measured correction.

During autonomous practice, the meter shows the active test target and phase,
including its own power and pocket. Old targets are hidden between trials.

Next-shot planning can test additional eight-ball bank directions when its
usual route finder has no route. Existing choices and the planning time limit
are preserved. These are simulated continuations, rechecked after the shot;
they are not guaranteed runouts.

Practice can correct one small spin-click discrepancy before pulling. It uses
the recorded click and measured spin, limits the correction to two pixels,
then checks the requested spin again. A repeated mismatch rejects that trial;
it never authorizes a shot merely because the correction was attempted.

Practice pauses briefly through a transient unreadable avatar timer during a
held pull. No input is sent until the same turn is freshly confirmed; a longer
gap still cancels at verified zero power. Reset feedback is retained locally.

After a pot passes its normal checks, established-group strategy can compare
eight wider aim/power errors. A small capped penalty favors less damaging
misses among otherwise close choices. These are contingency samples, not
miss probabilities or guaranteed safeties. The shot dropdown tooltip explains
the result; the main instructions keep their existing height. The complete
search stays inside its six-second allowance, and checked winning shots keep
their fast priority.

When a potting direction fails its input checks, the planner can try small
nearby aim and power adjustments within the same six-second search allowance.
At most two failed routes receive this extra search. Every new candidate must
pass the original outcome checks; early defensive fallback slots are retained.

The spin guide rejects a small number of circle-edge points from an overlapping
cue stick. Clean readings retain their existing position; the guide still
requires a visible, credible spin control and marker.

Companion 0.10.10 can retry a missing visible-control reading on a fresh,
stationary opening rack. Recovery is limited to two attempts, respects Stop,
and renews only after sustained healthy control readings.

Opening practice breaks compare small aiming and full-power input differences
before choosing a direction. Complete legal samples take priority over a large
nominal pot count. Preparation keeps its 1.5-second budget, requests full power
and centered spin, and independently checks the chosen shot before release.
This improves break selection; it does not guarantee a pot or a runout.

When a leading pot fails its input checks, the planner now gives other
already-found pockets a chance before repeating that route's variants. It
preserves power/spin tuning on good shots and early defensive fallbacks,
within the same six-second search limit and unchanged accuracy margins.

Practice preparation can wait up to 2.5 seconds for a brief table-map gap when
no mouse button is held. It resumes only after fresh scene, turn and cue checks;
held-pull cancellation and the overall ten-second input limit are unchanged.

Recommended power and its checked range use readable tenths in the route
instructions and power meter. The calculation retains its full precision.

Companion 0.10.9 reads the selected owned cue's levels. Predictions use those
levels even if Pass n Play still displays the previous opponent cue's stats.
Missing new cue readings pause exact advice; changing cues invalidates a
prepared shot. The original display readings remain in local evidence.

Practice retries one zero-power aiming click when the game still reports a
large direction error. It checks the fresh result before pulling; persistent
errors still reject the shot. The main panel identifies automatic game cue
stats instead of displaying a saved profile's potentially outdated cue name.

When attainable spin options are available, the early search includes draw
and both side-spin defensive branches within the same six proposal slots.
This gives those leaves a chance to pass outcome checks before the deadline.
Potting, position and sampled opponent replies still determine the choice.

Fine aim can use clear space closer to the cue when balls cover the far part
of the aiming line. Existing far-away pointer choices remain unchanged.
Practice still checks the actual game angle and predicted measured pull before
releasing the shot.

The shot planner alternates pot and safety checks so repeated fragile pot
attempts cannot consume the whole deadline before an available defense is
checked. It keeps comparing improvements, with the same outcome checks and
planning time limit.

Practice pullback now adapts its step size to measured game power. One slow
pull can reset to confirmed zero and retry without discarding an otherwise
valid shot; a repeated timeout on the same table/player remains bounded.
Power feedback is retained with the attempt for diagnosis.

Opponent reply probes visit dangerous pots and distinct balls before repeating
spin settings on one target. They use the verified local proposal helper when
available, within the existing time/node allowance. Finding no sampled escape
still does not prove a safety is inescapable.

Isolated brown solids/stripes now receive a dark-body outline check before
their scan positions are accepted. This repairs a displaced stripe that could
prevent the exact map from reconnecting near the end of a rack. Existing match
tolerances remain unchanged; unsupported or crowded outlines are not moved.

Armed practice saves compact, lossless table/spin snapshots beside its shot
measurements, using the existing clean browser capture. It waits for matching
stationary measurements and saves at most 40 frames / 12 MiB of PNG images
per batch, plus small measurement files. Changed spin settings are retained
even when the balls have not moved; ordinary aim movement is deduplicated.
This supplies alignment evidence without additional videos or hiding the app.

Shot selection can compare candidates on up to three CPU workers at once,
automatically using fewer on smaller computers. Each worker has an independent
physics helper; final outcome validation and game input remain coordinated.
The strategy deadline stays at six seconds.

Defensive ranking prioritizes the opponent's best pot over contact counts and
probes possible pot-and-follow-up sequences in dangerous sampled leaves.
Look-ahead search reserves time and simulation steps for later shots instead
of spending everything tuning its first pot. A bounded search cannot establish
perfect play, a guaranteed runout, or an inescapable snooker.

Armed strategy practice prioritizes legal shots. After four unsuccessful bounded
legal searches, it compares a last-resort foul with leaving the table unchanged
on timeout, allowing the opponent to place the cue freely in both cases. A foul
must materially reduce sampled direct pot access, retain friendly ball access,
capture no balls, and pass aim/power variations plus the measured-release check.
Otherwise it preserves the layout. This is an experimental geometric comparison,
not a calibrated win probability or a guarantee that no legal escape exists.
Ordinary shot recommendations remain legal; random fouls for data are not used.

Practice records preserve the actual planning frame and cue profile so a missed
turn can be reproduced with the same mouse reach and pixel spacing. The checked
route caption also covers defensive shots without calling them pot estimates.

When the best checked shot is a safety, remaining planning time now compares
additional thick and thin cut angles. A replacement must pass the same power,
aim, spin and opponent-reply checks. The six-second strategy budget and the
already checked fallback remain. This broadens defensive choices; it does not
guarantee a snooker or a win.

Shot recordings keep tracking an independently outlined moving cue when its
white body passes near its previous position. Real hand occlusion still blocks
tracking. This fixes missing measurements near the end of a recorded shot.

Isolated red balls now use a checked surface outline to correct shadow-biased
scan circles. Two retained positions improve from about 2.9 pixels of error to
under 0.4 pixels at four rendered sizes. Crowded bodies and hand graphics retain
their existing rejection rules; this does not change the physics or ball radius.

Practice planning checks ball-clear aiming space before preparing input. Contact
experiments also check legality at one percentage point below requested power,
matching the controller tolerance. Rejected pulls retain measured inputs for review.

Practice testing automatically recognizes an intact opening rack and requests
a full-power, centered-spin break. Version 1.8.134 compares a wider range of
front-ball cuts within the existing 1.5-second search budget. It rejects predicted
scratches and early 8-ball pots, then checks the actual measured pull before
releasing. A pot or retained turn is not guaranteed. Companion 0.10.5 adds guarded
reconnection for an unchanged mid-game ball set as well as a new packed rack.
Practice also retries small measured aim discrepancies before pulling the cue;
the final release still requires the original tight aim and power tolerances.

Version 1.8.128 adds a cyan ball-in-hand placement guide. After a foul, it compares
legal cue locations for a checked first pot and next-shot access. Ordinary play
shows where to drag the cue; an explicitly armed practice batch can move it,
verify the actual position at zero power, and recheck the shot. The companion
remains read-only. Search is bounded and does not prove the globally best spot.

Defensive ranking now gives stronger priority to preventing all direct legal
contacts. It checks thin visible edges, not only the ball-center ray. A **snooker
attempt** has no direct contact found by this geometry; a **defensive leave** still
permits one. Banks, kicks and spin can escape either, and are considered separately.
If input checks weaken the planned defensive leave or invalidate its next-shot
sequence, selection compares the resulting checked score with the other options.

Version 1.8.127 compares potting, simulated next-shot sequences and defensive leaves within a bounded search. The early geometric route stays visible while a checked alternative is considered. Selected physics routes show the actual cue path and an approximate cue-stop region; safety advice names the first ball and its power/spin without claiming a pot. Opponent coverage includes direct/bank pots and one/two-rail kicks, with bounded spin-escape samples and explicit unknown-opponent-cue assumptions.

The transparent drawing area now expands when the game moves beyond it. Waiting practice timer capture follows a moved or scrolled table without reusing stale HUD readings. The separate **Pot / position / defense comparison** practice family exercises the same guarded strategic choice; a failed search can still produce a clearly labeled contact experiment.

With a verified companion map, strategic checks keep the engine's ball positions and pocket contour fixed and vary aiming, power and spin inputs. A later collision can be uncertain while the intended pot remains valid; that cue path is dotted and its next-shot sequence is withheld. Visual-only routes retain their separate position checks. Exact strategy samples at least ±0.0015 radians of aim (and the green-guide tolerance), ±3% power and the neighboring combined-spin settings. These checks are bounded samples, not a guarantee against every input error.

Version 1.8.126 retains confirmed ball IDs throughout a rack while fresh rail alignment verifies positions. Initial and changed-window binding still need independent ball measurements. The automatic power/spin switch is on the main screen. Moderate combined side plus follow/draw alternatives use attainable targets, sampled power/position checks and eight neighboring spin inputs. Checked suggestions remain sampled model predictions, not perfect-shot guarantees.

Version 1.8.125 recognizes a bright face-on 8-ball number patch from its surrounding dark body, and refines visible purple-ball bodies during exact-frame matching. This recovers the recorded five-ball endgame without widening the matching tolerance or assigning projected positions as visual measurements.

**Defensive leaves — experimental** is a separate Practice testing option. It compares legal non-pot shots, favors fewer and harder direct opponent pots, and uses the player's next-shot accessibility as a small tie-breaker. All moving balls participate in the predicted leave. The measured pull is checked again before release; a changed defensive result is labeled a contact experiment. Saved reviews compare the actual settled opponent routes with the prediction. The practice sequence now covers center, side and combined spin. Normal strategic advice compares sampled defensive alternatives too; a limited search is never proof of an inescapable safety.

Version 1.8.124 resumes timed-out contact searches instead of repeating already tested inputs. Up to five short searches fit within the turn; progress is scoped to the scene, player and spin and clears on an owner change. Pocket-edge recovery now accepts a verified black-ball contour, preventing a visible 8 ball beside a pocket from disappearing from a sparse endgame map.

Version 1.8.123 avoids ball hit areas when placing the practice aiming pointer, skips unusable short cushion-facing rays, and treats an unattainable direction as failed at every power. A bounded direction search also finds legal contact experiments when a pocket jaw deflects the cue before it can reach a direct or mirrored target. These remain experimental contact shots, with measured first-hit, scratch and premature-eight checks before release.

An already verified table can continue through cue-stick occlusion when the same window/session still has fresh matching rails, cue and two visible objects. A new map still needs the original independent match; the two-pixel tolerance, live-measurement checks and eight-second expiry remain unchanged. Native recorder 0.7 waits for pocket transitions and residual spin before finalizing a shot record.

Version 1.8.122 fixes an 8-ball center fit near a cushion that could stall a sparse endgame map. The fit now uses surrounding captured pixels outside the cloth crop; matching tolerances remain unchanged. Practice also removes an obsolete pointer-start check that rejected a valid fine-aim position. Twenty-five measured combined-spin trials across eight attainable settings matched the recorded motion, including all fourteen intended pots. This verifies those measured shots, not perfect play or a universal screen-error limit. Combined-spin advice remains experimental practice only.

After a rejected pull, contact retries can now try another angle or power on the same ball. They exclude the failed input neighborhood, rather than permanently excluding the player's only legal target for that turn. The actual pull still must pass the legal-contact and scratch checks before release.

Version 1.8.121 reads group assignments alongside the fast practice timer checks. A new numbered-ball pot expires the open-table confirmation; a changed group invalidates a prepared shot before release. This prevents the controller from using an old open-table selection after groups are assigned. An explicitly experimental Combined spin trial family cycles left/right with follow/draw; ordinary combined-spin advice remains disabled.

Version 1.8.120 prevents failed searches from carrying a skipped board into a later player's turn. A confirmed new owner clears the previous turn's failures; retries go straight to legal contact experiments and prioritize nearby targets. Timer transitions and wait durations are saved in the local practice log. A ten-shot live rack finished in 131 seconds with all observed owner runs played and short timer waits recovering. Its separate wrong-group selection is retained as a failure and addressed in 1.8.121; the rack is not evidence of flawless strategy.

Version 1.8.119 adds experimental left/right spin batches at three strengths and checked pure side-spin alternatives for shot advice. Advice still requires a fresh exact table/control mapping, a stable pot under sampled power and position changes, and a matching pink target on the game's spin control. Combined side-plus-follow/draw strategy is not enabled. Interrupted practice pulls now require freshly observed zero power before release; a recorded eight-ball finish ends the batch even when the game hides its cue controls.

Version 1.8.118 lets practice testing use a nearby attainable aim after fine-aim corrections are exhausted. It preserves the original requested shot, recalculates the actual measured pull, and can take a legal contact experiment instead of skipping the turn. Wrong first hits, predicted scratches, premature 8-ball pots and stale measurements still block release. Normal advice keeps its existing accuracy requirements.

Version 1.8.117 adds practice leave ranking: compare predicted pots and prefer an accessible next shot after all balls stop. The selected next ball and the measured leave are recorded for review. This is experimental one-shot lookahead, not certified strategy. Every practice family can fall back to a legal contact experiment when no suitable pot is found. Search reserves time for that fallback within its two-second budget. Mid-turn startup also recognizes the remaining green timer sides instead of waiting for its bottom border to refill.

Already-correct measured spin is reused without a redundant control click. Endgame matching uses the independently fitted physical radius for the black ball and supports sparse tables with fresh rail and visible-ball checks. If the cue hides the spin control, practice testing turns it horizontally at zero power, sets the requested spin, restores the planned angle and checks the measured input before pulling.

Version 1.8.116 adds **Practice testing…**: explicitly start a limited batch of pots, banks, secondary-contact trials, or follow/draw trials on the open practice table. The app plans, uses fine aim, checks the game's measured angle/spin/power, shoots, and saves a local review without per-shot assistance. Keep Chrome in front; Escape stops the batch; accidental mouse movement resets active input and retries. It does not open new games or opponents. Experimental trials can miss and do not certify ordinary shot advice. Normal advice settings are restored when the batch stops.

Fine aim now searches for a precise mouse pixel along the aiming ray instead of always rounding at its cushion endpoint. Arrow controls retain 0.05° steps and Shift for 0.25° steps. Practice tests reuse this aiming code and keep the exact-angle check before pulling.

On a newly loaded rack, take the opening break to initialize the companion. If neither player has an assigned group afterward, confirm **Open table** in Practice testing (or explicitly add `--practice-open-table` to the batch command). A readable assigned group takes precedence and clears that confirmation. Unknown groups otherwise pause the batch.

All practice trial types can fall back to an explicitly labeled contact trial when no predicted pot fits the search budget. These experiments require a legal first contact followed by a cushion/pocket, with no predicted scratch or premature 8. A measured pull that loses its promised pot but retains this contact can continue as a contact experiment; the original pot plan is preserved. Pot trials and contact trials are reported separately. The final held-pull simulation checks the actual measured inputs before release. Unknown turns, groups, stale maps or unavailable input can still pause testing; this does not guarantee a shot on every turn or enable real-match autoplay.

Saved trial plans, measured inputs, results and reviews are in `%LOCALAPPDATA%\8 Ball Pool Aim\Practice Tests`. Short measurement records replace continuous video for these checks. The local development command is `launcher.py --practice-batch 3 --practice-table --practice-family pots` (families: `pots`, `banks`, `collisions`, `spin`, `side`, `mixed`, `defense`); `--stop-practice` stops the current batch. Commands retain the same turn, scene, focus and measurement checks as the controls.

Version 1.8.114 adds a bounded exact-physics search across legal balls when geometry finds no pocket route. It preserves the existing pot, scratch, power-range and position checks, and updates target, path and power together. It also retries skipped spin options once when Chrome regains a fresh, visibly matched spin control. Accepted advice stays unchanged; stale scenes and exhausted spin searches do not repeatedly restart.

Version 1.8.113 adds bounded follow/backspin alternatives after centered-spin advice fails. This requires fresh matched Exact Measurements and the verified DPR-1 spin-control mapping. Advice uses an attainable game setting, checks the pot and scratch outcome at ±3% power and small position/aim variations, and draws a pink click-through target on the game control. The target turns green only when the game confirms the requested spin. Unsupported or changed mappings do not produce nonzero advice. Current settings are preserved; side-spin strategy and next-shot optimization remain deferred. All searches share the six-second budget.

Version 1.8.112 can find a checked physical alternative for the selected legal ball when its geometric route has no checked power. With fresh bound Exact Measurements, automatic search may switch the selected pocket and updates the green contact, full object path and recommended power together. The complete search has a six-second budget, keeps center spin, checks ±3% power and small aim/position errors, and never changes a route during a pull. Manual pocket choices stay on their chosen route; next-shot stops can still be sensitive.

Version 1.8.111 checks moving object balls against every simulation step, preventing a simplified drawing segment from creating a false mismatch at a curved pocket jaw. Existing shot reports are recalculated; comparison tolerances and predictions remain unchanged.

Version 1.8.110 skips redundant friction calculations for balls with zero motion and zero rotation. Frozen full-path, collision and timing checks remain identical; moving or spinning balls still receive the complete update.

Version 1.8.109 automatically reviews completed Exact Measurements companion shots in the background. The controls report whether measured travel and stops match the calculation, whether a mismatch needs investigation, or whether evidence is incomplete. Reports stay locally in **Shot Checks**; no video or manual power entry is needed. This checks physics data, not screen alignment or whether a green suggestion is reliable. Cue respots and incomplete captures cannot receive a pass.

Version 1.8.108 also restores exact maps when the cue is hand-covered and six
or more independently matching objects spread along a side of the table. Spread
is checked in two dimensions regardless of orientation, with the same matching
tolerance, minimum baselines, identity, stationary-state and freshness guards.

Version 1.8.106 measures aim uncertainty at the first contact or stopping point,
independently of animation sampling. This corrects exaggerated errors on long
shots that could suppress usable power advice. The retained practice pot now
passes the same contact/pocket checks at 37-43% power; its leave remains marked
sensitive. Physics constants, error margins and spin advice restrictions are
unchanged. No companion reload is needed.

Version 1.8.105 fixes a live table-binding rejection where eleven objects match,
but none is far enough from the cue individually. The whole matching set now
establishes spatial spread; the two-pixel tolerance, freshness, ball-motion and
window guards are unchanged. Companion 0.9 and host 0.5 need no further reload.

Version 1.8.104 keeps Player 1's group and confirmed potted identities through
turn changes and partial HUD readings. With a fresh, independently matched
companion map, green power searches use the same exact numbered obstacles,
measured cue stats and verified pocket contour as the current-shot preview.
Six spread-out matching object balls can establish that map even when visual
recognition mistakes the hand or another ball for the cue.

Companion 0.9 selects the unique visible cue controller from a bounded set of
observed handles; hidden or ambiguous controllers cannot supply live aim/power.
Host 0.5 records fresh prelaunch control status for diagnosis without video.
Reload the extension after updating, then Start on the selected game tab.
Real-match live validation remains pending. Exact-input replay of eight saved
shots is not proof that the old overlay displayed the same inputs or advice.

Version 1.8.95 prevents the recording tracker from switching to a striped ball
when the placement hand covers the cue it was following. It retains the last
reference and waits for readable pixels, keeping false centers out of new test
recordings. This change does not relabel the live ball map.

Version 1.8.94 can use the optional local companion's actual power, aim, spin and
ball positions for the current-shot preview after matching the visible table.
The power meter identifies these readings as **Game power**. Stale, moving,
unmatched and unsupported states fall back to the existing visual workflow.
Known pocketed object balls in the return tray no longer disable these readings.
They are excluded from collision paths without changing the remaining body IDs.
Cue scratches, unknown transitions and insufficient visible matches still decline.
Ball numbering,
green routes and automatic spin recommendations still use their existing gates;
exact input physics checks do not certify every displayed shot.

Companion 0.5 saves matching spin adjustments with the shot, including canvas
and pointer geometry, without creating videos. It preserves that evidence when
the live control resets during release. General nonzero-spin advice is still
under verification. Current-shot previews using measured nonzero spin no longer
simultaneously tell the player to center the spin control.

Version 1.8.90 retains the final rolling steps until the reference engine reaches zero velocity. Read-only live measurements independently verify right/left spin, topspin, pocket-jaw rebounds and a 62-contact cluster against exact launch and settled states. These checks validate the physics for those inputs; screen measurements remain the main accuracy limitation, and general nonzero-spin advice remains disabled. An optional local Chrome measurement companion is prepared separately; see [setup and limits](browser_companion/README.md).

Version 1.8.88 treats subpixel centered-dot noise below 1% of the control travel as zero spin. Larger measurable near-center offsets remain active. An independently measured two-jaw stop improves from 0.31 to 0.045 pixels; another bank improves from 0.77 to 0.09 pixels. These are individual trials. General nonzero-spin advice remains disabled.

Version 1.8.87 corrects pocket attraction and capture timing inside repeated collision searches, matching 252 isolated engine cases. Recordings retain lossless spin-control pixels even when live readings are unavailable. Fresh straight-bank and two-rail topspin tests have 0.77 and 0.83 pixel endpoint discrepancies, respectively. A curved-jaw topspin shot still differs by 2.37 pixels with independent center measurements. These are individual measurements, not an accuracy guarantee; general nonzero-spin advice remains disabled.

Version 1.8.86 prioritizes aim, spin and turn readings while F8 prepares a hold. Routine fitting and ball-map work resume afterward. For a cue with a calibrated visible pull range, F8 waits for a fresh matching resting-cue image before pressing the mouse. A traced failure used a 1.70-second-old reference; patched native holds accepted fresh references around 0.16–0.36 seconds old. This fixes a preparation failure, not all unreadable-cue situations or shot physics.

Version 1.8.85 compares each ball's collision sequence independently: unrelated events may swap timing without changing the shot. A ball captured in the same pocket is no longer rejected solely because its final captured coordinate differs. Changed contacts, pockets and jaw paths remain uncertain. A new measured yellow-ball corner pot, including later cue/brown contacts, has a 0.22-pixel cue-stop discrepancy against the visible outline without fitting physics. Its alternate narrow-pocket jaw warning remains in place.

Version 1.8.84 tests small cue-position, aim-angle and ball-center changes before confirming sampled route power. It distinguishes a pot that survives these checks from uncertain stopping positions. Fragile estimates remain visible as dotted paths with an uncertainty label; cancelled or unfinished checks cannot confirm a route. The checks use a bounded background budget and preserve the existing physics parameters. A retained contact/bank replay reveals over 30 pixels of stop variation from subpixel input changes. Passing these samples is not a probability or guarantee of success.

Version 1.8.83 uses small visible spin offsets around center (up to 5% of the control range) in the live shot estimate instead of silently rounding them to zero. The reading freezes for each pull. Green route advice still assumes center spin, and larger offsets remain under validation. A recorded one-cushion shot agrees within 0.21 pixels using the measured dot, versus 3.18 pixels when assumed exactly centered. This is one independently checked result, not a general accuracy guarantee.

Keyboard power preserves an already aligned pointer across one-pixel browser rounding, avoiding unnecessary aim changes while preparing a hold. Fresh angle and contact checks still cancel a changed shot before pressing the mouse. A recorded native F8/arrows/Enter practice shot verifies the hold, adjustment and release sequence.

Version 1.8.82 can refine a cue covered by the game hand from four distinct, agreeing game aim lines as you rotate your aim. It requires fresh evidence from the same ball map and declines conflicting, nearly parallel or uncertain lines. Recordings also preserve at most three exact table PNGs with frame and coordinate information; duplicate AVI output stays off.

A uniquely tracked stationary ball now keeps its established identity when a moved same-color ball supplies a weak duplicate reading. When exactly both color partners remain, the known stationary member resolves the ambiguous one. Strong conflicts and ambiguous movement remain unknown; a hand cannot inherit the cue identity through this rule.

Version 1.8.81 refines isolated yellow-ball centers from their visible surface. Five game contact markers independently locate a retained yellow ball: the previous scan was 1.29 pixels away, and the refined center is 0.11 pixels away. A separate recorded bank/contact replay improves the cue endpoint from 9.31 to 1.90 pixels without retuning physics. Unclear, crowded or guide-contaminated images retain the existing center. See [measurement evidence](calibration_evidence/v1881-yellow-center-review.json). Nonzero spin advice remains under validation.

Version 1.8.80 recovers visible power when the game hand covers the resting cue tip. If the usual texture match fails, two separate clear shaft sections must agree; missing or conflicting evidence remains unknown. Returning the cue forward still returns the reading to zero. A new autonomous topspin trial includes two cushions and a ball contact, with a 0.17-pixel cue endpoint discrepancy using measured shaft travel. This is one checked trial, not a general spin or pocket-jaw guarantee. See [trial evidence](calibration_evidence/v1880-hand-shaft-review.json).

Version 1.8.79 removes duplicate AVI creation from normal recordings. Timed playback and frame stepping stay available through **review.html**, using the saved images directly. Low disk space stops capture while preserving existing frames. Small lossless spin-control crops retain exact marker pixels for measurement; identical crops share one file. This changes recording storage, not the physics model.

Version 1.8.78 refines accepted recorded cue centers from the full-resolution ball outline after identity and hand checks. Independent guide measurements and display-scaling regressions verify the recorder coordinates.

Version 1.8.77 preserves the recovered 8-ball identity through the final scan pass that checks full ball surfaces near pockets. A complete table-scan regression covers the reflected ball that exposed this issue live.

Version 1.8.76 reads the brightness across an already confirmed white aiming line for finer angle measurements. It excludes the cue and nearby hand, and keeps the original read when evidence is incomplete. Known-angle renders and six independent contact-circle checks verify the refinement. A reflected, isolated 8 ball can also retain its identity using two agreeing gray outlines. Spin recommendations remain under validation.

Version 1.8.75 separates an identified, isolated 8 ball from its blue cloth shadow before refining its center. Two gray-surface thresholds must agree; covered, crowded, unclear or wrong-identity candidates stay unchanged. An independent contact-marker measurement agrees within 0.25 pixel. One high-power replay reduces cue endpoint error from 235 to 1.3 pixels, while the 8 ball's later jaw rebounds remain uncertain. See [black-ball evidence](calibration_evidence/v1875-black-center-review.json).

Version 1.8.74 removes half-pixel rounding from clear ball-contact markers, including those with an outgoing white line. The incoming aim and outgoing direction remain independently measured. Six stationary contact angles expose up to 0.65 pixel of old radial inconsistency; three held-out angles are now within 0.02 pixel of the independently sized contact arc. This measures marker consistency, not universal shot accuracy. See [contact evidence](calibration_evidence/v1874-object-contact-review.json).

Version 1.8.73 refines the starting point along an already measured aim line from the visible cue outline. Changed scan guesses no longer shift the same stationary cue by over a pixel; the measured direction and ball map stay unchanged. Covered or uncertain outlines retain the existing reading. This improves input consistency; it does not certify all spin or jaw outcomes. See [cue-origin evidence](calibration_evidence/v1873-cue-origin-review.json).

Version 1.8.72 automatically refines the physical table from full-resolution rail artwork, anchored by independent game contact-marker measurements at two raster sizes. Two stable observations are required; different windows/layouts cannot reuse the old fit. The overlay and ball identity markers stay in place. Unknown or covered artwork falls back to the existing mapping. Five retained spin/jaw trials improve, but sensitive jaws and nonzero-spin advice remain under validation. See [precision evidence](calibration_evidence/v1872-precision-review.json).

Versions 1.8.68-1.8.71 corrected side-spin/contact ordering, recording coordinate projection, fixed 5 ms engine frames through full power, and successive ball contacts within the same frame.

Version 1.8.67 shows live Aim matched / Aim off feedback below the table before you pull the stick. Line up first; the card adds measured power when you begin pulling. The aim card also works with the power preview switched off and clears green confirmation when its reading expires.

Version 1.8.66 fixes the pull-meter aim indicator rejecting ordinary fitted long game lines. Both long fitted lines and refined short contacts can report direction agreement; stale, manual or unfitted readings remain unconfirmed.

Version 1.8.65 moves the pull meter and its aim/power indicators below the bottom pockets, keeping the playing surface clear. Its native overlay region includes the new position and stays click-through during Play.

Version 1.8.64 adds a separate green-direction alignment indicator beside measured power. **Aim matched** requires a fresh, precise reading of the selected route and preserves that reading during the pull. Power matching is shown separately. The direction threshold also limits contact displacement, making long shots stricter. Matching means the measured direction agrees; it does not guarantee a pot.

Large spin offsets now use the complete visible red ring instead of clipping its outer pixels and biasing the measured center inward. Recordings retain candidate HUD coordinates marked as unvalidated. Offline nonzero-spin launch, cloth motion and rotated-cushion states match 3,360 extracted-engine reference states. The visible-dot range, side-spin screen direction and actual nonzero shot outcomes still need verification, so live nonzero recommendations remain disabled. See [motion evidence](calibration_evidence/v1864-spin-motion-verification.json).

A stationary pocket-lip ball keeps its measured position without disabling every unrelated power preview. A path approaching that ball stops at an explicit uncertainty guard. Existing sensitive-jaw limits remain.

Version 1.8.63 recovers colored object balls that straddle a pocket lip using surrounding pixels at the original table scale. The retained orange 13 is detected at four sizes and blocks the orange 5's direct and bottom-bank routes into the occupied top-right pocket. A blocker does not need a known number to reject that route. The live preview also confirms the 13 and selects a different route. These changes preserve ball radius, alignment and physics calibration.

The spin investigation now verifies the launch arithmetic against the extracted engine routine in 1,080 cases. The game clamps normalized spin to a unit disk and multiplies it by the cue's Spin-stat factor before launch. This verifies supplied-spin initialization, not the entire screenshot-to-shot chain. Nonzero control mapping, collision outcomes and strategic spin recommendations remain pending validation. See [spin evidence](calibration_evidence/v1863-spin-code-verification.json). Re-reading the two old bank outliers with the current pre-shot guide detector reduces their errors from 19.72/20.73 px to 2.92/4.01 px without changing physics; this is a retrospective check, not new live validation.

Version 1.8.62 reads the visible game spin control and its red dot. In Play, a pink ring marks the centered-spin target directly on that control and turns green when the observed dot matches. The ring is click-through, follows display scaling, and disappears when its reading is stale or the game is hidden. A visibly off-center game setting withholds the current-aim engine estimate instead of treating it as centered spin. Nonzero spin percentages and advice remain unvalidated; this release provides center matching only.

Recordings store the observed control center and dot pixels separately from the app's spin setting. Ball-color identification also excludes shadowed cloth from a stripe's color estimate and recognizes a narrow brown stripe rim without relaxing cue recognition. Retained scenes cover the red/brown stripes and the cue under a moving hand.

The approved [improvement roadmap](IMPROVEMENT_ROADMAP.md) preserves next-shot position, legal safety selection, and advanced banks/kicks. Those strategy features are deferred until shot predictions are dependable. Existing power calibration and physics coefficients are preserved.

Version 1.8.61 reserves six lines for the green shot instructions so changing routes does not repeatedly resize the controls. Longer text or larger fonts can reserve extra space, which remains available for the session. Above-table HIT/CUE labels have more vertical padding, and the overlay window now includes the full label and warning area.

Ball identification includes visible pocket-edge pixels outside the cloth, correcting the retained orange solid/stripe pair. A cue identity can no longer transfer to a nearby unidentified hand; a scan that cannot establish the cue remains unassigned. The recorded red prohibition icon and its palm are excluded by their UI shape. These fixes do not guarantee identification of every covered or low-resolution ball. Automatic-scan diagnostics now preserve the corresponding scan pixels.

Version 1.8.60 improves the measured centers of isolated green balls and the reading of shallow white aim lines. The visible body must pass two brightness checks, be filled and round, and be clear of neighboring balls before a center is adjusted. The saved table alignment, ball radius and physics coefficients are unchanged.

On the retained near-jaw/green shot, cue endpoint error falls from 5.04 px to 0.70 px; resized versions remain within 1.12 px. A fresh 21.96% centered-spin collision, recorded after freezing the green fit, predicts the return contact from the cushion. With the improved automatic guide reading, both measured endpoints are within 1.04 px. The guide-reading fix was developed from that new clip's pre-shot pixels. These are specific replay results, not a guarantee for all shots: the older crowded fixture still includes 5.33 and 7.24 px errors, and the previously reported bank failures remain unresolved. See [precision evidence](calibration_evidence/v1860-green-center-investigation.json).

Recordings now require continued cue movement across multiple frames before recognizing a shot. A single false bright marker or disagreement with an old saved cue location cannot prematurely end a recording. Use the usual desktop shortcut and keep game spin centered; no new calibration recording is required.

Version 1.8.59 removes the legacy 10–85% restriction from game-stat previews: measured power now covers 0–100%. HIT/CUE text sits above the playing surface. The green contact marker and route simulation share the physical contact radius, while identity rings retain the visible outline radius.

Selected green routes automatically get a bounded centered-spin power search. A displayed percentage must hit the selected ball first, follow the selected bank route into the selected pocket, avoid other pots and scratches, and also pass at ±3%. The main panel explicitly says when no checked power is available. Advice does not change game controls or the user's preview settings. Both selectors use dark text on light backgrounds with explicit dropdown arrows. Jaw continuations must agree across pocket variants and small screen-frame offsets; sensitive paths remain visible as faint dotted candidates, without a claimed final stop. The latest reported 90.9% pull now produces its red target path in recorded-input replay. See [review evidence](calibration_evidence/v1859-recording-review.json).

The physical table frame now comes from independent measurements of all four cushion guides, separately from the visible cloth and ball outlines. A retained jaw error improved from 326 px to 1.2 px. A fresh 29.5% practice shot, including a near-jaw rebound and another ball contact, improved from 11.4 px to 5.0 px at the cue's final position. Eight of ten retained clear-bank cases are within one visible radius; two still fail. These results do not establish no-miss accuracy. See [fresh shot evidence](calibration_evidence/v1859-live-jaw-review.json) and [rail measurements](calibration_evidence/v1859-rail-measurements.json).

The following entries describe earlier releases and their restrictions at the time.

Version 1.8.57 prevents the pocket path from jumping between geometry and physics while holding a cue pull. A compatible power-only update can retain the last estimate for up to 750 ms, labeled with both its power and the current pull. Slower updates, unavailable power, a changed map or a new pull cannot display that old estimate. The display stays in power mode until release, and recordings preserve the displayed power separately from the current measurement.

Long direction guides stay visible while aiming a bank. An old saved power target cannot replace them with a short hypothetical roll. A measured pull switches to the current-power estimate; release restores the direction guide. Explicit selected-route power previews remain available. Idle current-aim simulations are skipped, and recordings distinguish direction guides from power estimates. The reported brown-7 setup is retained as a regression test.

Version 1.8.55 keeps explicitly started recordings running when another window hides the overlay. Background frames contain the game; stale aim and power measurements are omitted. Clear cushion-ending game guides now retain bank previews. Near a pocket mouth, engine-based previews stop with **pocket edge: uncertain**, withholding downstream stops that depend on an unvalidated jaw encounter. These checks apply in practice and two-player mode; turn and group controls remain available near the top.

The inspected two-player table has regular and tighter pocket contours. Collision arithmetic passes 460 synthetic engine comparisons, but a fresh grazing-jaw shot exposed sensitivity to a half-pixel input shift. This release does not claim accurate jaw continuations. See [the retained failure](calibration_evidence/v1855-jaw-review.json).

Version 1.8.54 adds a game-stat center-spin estimate for ball contacts, later collisions and cushions. Physics uses effective Force levels, not cue names; upgrades retain the stat model. The incoming white guide and outgoing normal are kept as separate measurements. The existing measured setup switches automatically; other profiles can use **Power, spin & cue → Use game stats for this cue**. Names remain labels. Enter the current effective stats, including bonuses; the app does not yet automatically read equipped-cue upgrades.

An independent 36.459% center-spin shot puts all eight affected endpoints within one 8.9-pixel radius, with cue/first-object trajectory errors under four pixels through the first impact and rebound. Some older bank and thin-cut recordings still fail that limit. Other Force levels use the inspected build's default stat formula but have not been checked in live shots. Intentional spin, pocket jaws and automatic power/spin advice remain restricted. See [engine findings](ENGINE_FINDINGS.md).

Version 1.8.53 preserves the measured white guideline when preparing keyboard power. Pointer placement uses the fitted line position and a distant clear point to reduce rounding error. A changed contact marker or aim cancels before mouse-down. Power profiles and physics are preserved.

Version 1.8.52 fixes a ball-map freeze when a horizontal cue shaft is mistaken for the top cloth edge. With five pockets already verified, the detector uses the opposite edge and the table's 2:1 shape to recover the obscured edge, then verifies the sixth pocket. Missing or covered pockets still reject the alignment. Physics, power calibration and ball radius are preserved.

Version 1.8.51 refines the center of a clearly visible hollow contact marker when the outgoing game guide is too short to read. This reduces pixel-rounding errors on thin cuts. Incomplete or noisy rings retain the existing fallback. Physics and cue calibration are preserved.

Chrome does not need to be maximized. Alignment follows the detected table, and shot distances use table-relative units. Smaller rendered balls can reduce visual recognition precision; changing window size does not require a new power calibration.

Version 1.8.50 reads the outgoing game guideline across cushion edges and rejects disconnected bright rail pixels from its angle fit. Ball maps, alignment, power calibration and physics coefficients are preserved.

Version 1.8.49 distinguishes a yellow-striped 9 partly covered by the brown cue shaft from orange 13. This prevents the false duplicate 13 from clearing the real stripe's label to 5/13?. The change uses visible yellow pigment and retains uncertainty when that evidence is absent.

Version 1.8.48 prepares keyboard power before holding: it keeps a suitable current pointer, waits for fresh game pixels after positioning, and freezes the resulting aim/contact. This prevents the previous pre-pull contact from surviving a small aim change at mouse-down. Escape, focus loss, stale images or a changed map cancel preparation without pressing the mouse.

Version 1.8.47 reads shorter visible outgoing game guides before falling back to rounded ball centers. This corrects the recorded blue-2 direction and removes its false marginal cue-bank prediction without changing physics calibration. Regression checks cover three image sizes and reject absent or insufficient guide lines.

Version 1.8.46 adds optional keyboard power beside fine aim. Enable it, aim normally in the focused game, then press **F8** to hold the mouse on a clear part of that aim line. **Up** pulls farther, **Down** eases forward, and **Shift** increases the step from one to five screen pixels. **Enter releases to shoot**. **Esc** (or F8 again) returns to the starting pointer position, waits briefly and releases. Do not move the physical mouse during a keyboard pull. Watch the measured cue-power meter; keyboard steps are pixels, not assumed percentages. Focus/window/map changes or a 20-second timeout reset and release the hold. Closing/disabling also releases owned input. Cancel is a pointer reset, not a game-engine undo; test it in practice. Keyboard power starts off every launch. Physics calibration is unchanged.

Version 1.8.43 restores the blue cue-placement ring and center-hit arrow for the 20% blue-2 contact test. The marker stays visible after closing the setup window and while placing the cue. Physics and power calibration are unchanged.

Version 1.8.42 refines short contact guides from a clearly visible cue shaft. The incoming cue direction and outgoing object direction remain separate when drawing the deflection. Four retained close-shot angle errors reduce to at most 0.13 degrees, with longer guides unchanged. This improves geometric direction; contact stopping and spin recommendations remain restricted. Physics and power calibration are unchanged.

Version 1.8.41 retries a missing recording frame on the next vision tick instead of waiting another full job interval. This reduces pre-shot cue-reference expiry during capture stalls while preserving frame-age, changed-aim and pull-session checks. Power and physics coefficients are unchanged. See [the latest contact check](calibration_evidence/VALIDATION-1.8.40-CONTACT.md).

Version 1.8.40 restores clear-roll previews when unrelated object-ball markers overlap in a distant cluster. The background worker checks every predicted leg and the stop against every ball with an uncertainty margin; nearby balls still suppress the unvalidated contact-stop estimate. Power and physics coefficients are unchanged. A fresh 60.8% three-bank recording passes the frozen model's bounce and stop criteria; see [the independent check](calibration_evidence/VALIDATION-1.8.39-INDEPENDENT.md).

Version 1.8.39 restores the power meter when a pull starts on a cushion just outside the fitted cloth. The press area includes a narrow rail border on all four sides; menu-origin drags and cue-ball placement stay excluded. Power calibration and the 1.8.38 rebound model are unchanged.

Version 1.8.38 improves bank predictions by transferring normal travel and roll together at cushions. The identified, unmodified Bearpaw calibration updates automatically; the power curve, cue-pull measurement, cloth friction, ball-contact response, table alignment, radius and spin setting stay unchanged. Eleven retained bank comparisons pass the existing tolerance, and the two later multi-bank recordings meet the tighter five-pixel contact and one-radius stop targets. These are recorded comparisons, not a guarantee of pocket accuracy; spin and ball-contact stopping advice remain restricted. See [the validation report](calibration_evidence/VALIDATION-1.8.38.md).

Version 1.8.37 rejects white pointer pixels when fitting the game guideline and measures visible cue pull between normalized pixels. The identified Bearpaw calibration converts its full-pull reference and power-curve coordinates together, preserving launch speed as a function of shaft travel. Custom profiles, table alignment, radius, spin and collision coefficients are preserved. Recorded bank comparisons improve from 7/10 to 9/10; the older angled miss remains documented, and ball-contact/spin stopping advice remains unvalidated. No new calibration recording is needed for this update.

Version 1.8.35 recovers automatic vision work when Qt retains an old mouse-button state or a completed worker remains queued. Late results from an older worker cannot overwrite a newer job or map. Current native mouse state still protects real drags, while stale event state no longer traps Play/Edit switching or Close. Recordings now include refresh-health diagnostics. A live stationary-table check retained all 16 markers and aim paths through 505 frames; collision stopping accuracy remains under calibration.

Version 1.8.34 measures visible cue pull when a short incoming guideline is slightly misaligned with the wooden shaft. A bounded fit to a long, narrow shaft corrects texture sampling without changing game aim. It preserves session checks, zero return and the mouse-estimate fallback. The reported close-contact shot measured 22.1% visible pull although the old fallback displayed 25.5%. Physics coefficients are unchanged; collision-stop advice remains excluded while its distance error is investigated.

Version 1.8.33 separates the incoming guideline from pointer/contact-ring pixels and reads a clear outgoing object line to reduce sensitivity to marker-center error. It restores visible cue-texture power measurement in the recorded center-hit setup. Physics coefficients and calibration settings are unchanged.

Version 1.8.32 adds a restricted Bearpaw clear-roll trial: centered spin, 10–85% power, and cushion rebounds. It preserves geometric guides while predictions are pending or outside the trial scope. Nine retrospective observed-direction checks pass, followed by an independent 59.6% multi-bank pass. Version 1.8.33 also passes independent 20.2% cut-shot and near-center stopping checks using saved live inputs; the near-center target stop is close to the tolerance limit. These are specific shot results; broader ball-impact and spin recommendations remain excluded. See [CALIBRATION.md](CALIBRATION.md) for current evidence and the next test.

Version 1.8.31 finishes table alignment against the recording's own video frames before a shot. A browser content shift during setup no longer leaves the recorded lines in the old position. Alignment locks when cue motion starts; a later coordinate change ends capture and is rejected for calibration. Pre-shot corrections reset the motion baseline so moving the table does not count as hitting the cue.

Version 1.8.30 keeps a stationary practice map and its live aim when the timer changes players, while clearing the old suggested target and reading the new player's group. Real ball departures still trigger recovery. A dark pointer covering an established cue can retain its connected guideline without creating a new cue from the pointer.

Version 1.8.29 recovers a partly covered cue when grayscale and brightness outlines agree on its center and the game guideline passes through it. This handles the practice hand obscuring the white-circle detector, while rejecting the palm and declining outline recovery without a connected guideline. Known stationary centers retain their established position through pointer occlusion.

Version 1.8.28 rejects the tapered placement palm as a new cue. A pointer covering an already mapped cue no longer counts as a ball departure, and its connected guideline can remain readable without moving the marker. Complete-rack centers are checked again after UI fragments are removed; clear paired brown surfaces correct weak 7/15 digit readings. An unreadable cue remains unassigned until it is visible. These changes preserve the saved table, ball radius and cue physics.

Version 1.8.27 reuses the recorder's motion tracker while a shot is moving, pausing full ball scans until motion clears. Pre-shot map recovery and held-cue power readings remain available, and expired motion reports cannot keep scanning paused. This removes unnecessary full-table vision work during recorded travel; it does not claim that capture timing or the rebound model is calibrated.

Version 1.8.26 separates measured cue pull from the requested target. The live meter displays one decimal place, names an unreadable-cue mouse estimate, and confirms the target in green only after three fresh, distinct readings of a held cue within 0.6 percentage point. Opening or selecting a practice setup sets its target power; merely restoring the hidden dialog does not change saved power or spin. Recordings retain measured power and target confirmation separately. This corrects the old 75% mouse reading that corresponded to 71.2% visible cue travel. Saved alignment and cue coefficients are unchanged; the failed physics trial's stopping and power/spin advice remain paused.

Version 1.8.23 fixes aim lines and the pull meter staying unavailable when recording begins with a stale ball map. Throttled recovery scans now use the cached video frame, wait while the mouse is held, and leave table alignment and radius alone. The blue practice setup guide stays visible after its popup closes; use **Show setup guide on the table** to hide it. Recording status shows when map recovery is underway.

Version 1.8.22 adds **Record shot (auto-stop)** and **Practice calibration guides** at the bottom of the app. Recording targets 30 fps with Windows Graphics Capture, retains capture timestamps and timing-quality checks, and stops after observed cue motion followed by two seconds of table stillness (60-second maximum). The recorder reuses its video frames for live aim/pull readings, avoiding a second capture and heavy table rescans during a test. It can track one unambiguous visible cue ball even when the app has no cue selected.

Saved recordings include raw frames and `review.html` with timed playback, frame stepping and optional app lines/diagnostics. Playback reads the saved JPEGs directly; new recordings do not create a duplicate AVI. Exact spin-control pixels are also retained in small, deduplicated PNG crops. Open recordings, open the newest folder, then open **review.html** to compare estimates with the real shot. Everything stays local; browser chrome and visible controls are included, with no audio or upload. A timing pass is not a physics-accuracy pass.

The practice guides cover repeated straight rolls, power levels, normal and angled cushions, a frozen-model multi-bank check, ball contact, and finally spin. They draw a setup ring and arrow and label the recording; they do not take shots, change physics, or mark stages passed automatically. Hold a measured pull briefly before releasing so the maximum is visible. The zero-spin calibration investigation and its remaining limits are documented in [CALIBRATION.md](CALIBRATION.md). The earlier failed profile is superseded by the restricted 1.8.32 clear-roll trial.

Power measurement now matches the cue's tip-side texture between frames. Version 1.8.20's brown-edge reader could mistake an angled brown rail for the shaft and undercount a pull. The recorded latest shot demonstrates the failure: its old color-edge estimate was 61 pixels, while the same cue texture moved 91 pixels. The previous 58% interpretation of that shot is superseded. The four training clips measure 25, 52, 74 and 104 pixels of movement; the independent 60% clip measures 63 pixels. The saved Bearpaw full range is updated to 104 pixels at normalized table width 660. Missing, ambiguous, clipped or stale texture falls back to the labeled mouse estimate. Returning the cue to rest still reads zero.

The numerical simulator now advances to the actual cushion contact point, reflects there, and spends the remaining fraction of that step traveling away from the cushion. The previous clamp shifted oblique contacts and discarded travel after impact. Rail and pocket event timestamps use the contact time.

These are input and numerical corrections, not a claim that the game physics is calibrated. Additional cushion and speed models were fitted only on the four training shots, then checked on the independent 60% roll and the latest collision recording. The strongest training fit with a shared power law still misses the independent stop by about 25 pixels, and the collision outcome is not fully reproduced. No experimental cushion parameters or power law are included in the app; failed-trial stopping and power/spin advice remain paused. Saved table alignment, radius and mouse calibration are preserved.

Version 1.8.19 fixes the repeated-scan regression introduced by the placement-hand rejection. An established cue is retained while its white body still occupies the mapped center; moving hand graphics alone no longer invalidate the map. Fresh scans require a visible filled circle, with a connected guideline where available, instead of selecting the palm. Unreadable occluded cues can still require waiting for a clearer view.

Geometry now retries a missed hollow contact ring with the same shape/ray checks and uses valid cushion-contact rings as well as ball-contact rings. On the recorded thin bank, this reduced the projected lower-cushion crossing error from over 100 pixels to under 25 pixels without changing saved radius or table edges. It does not calibrate the game physics: banks and post-collision cue paths remain approximate, and the failed trial profile's power/spin/stopping estimates stay paused. "Aim matches" now requires the computed first-hit ball and destination pocket to match the selected route; a small angle error alone cannot confirm a pot.

Recording timelines now save the selected route and complete geometric paths as well as physics diagnostics, including when physics is paused.

Recording status and its countdown now appear in the controls, without a banner over the table's geometry text. Recordings can start after game alignment even when the cue is unknown or the ball map is waiting.

Version 1.8.16 follows the active player's group in practice, clearing the old target and green route on a confirmed turn switch. Player 1-only mode still waits for your turn. **Auto align + scan and the turn mode are on the main screen**, beside automatic target selection. The route explanation grows with its text so the second sentence remains visible.

Version 1.8.17 records the full visible game browser window, including the fixed spin control and controls farther from the table, throughout each clip. Play normally: no opening, closing, extra clicks, or one-second spin step. The recording includes browser chrome but no other applications. The timeline still distinguishes the app's estimated spin from unmeasured game spin; an unreadable control remains unknown.

Version 1.8.15 adds automatic browser/table discovery, turn-aware stationary scans, and automatic legal target/route selection. On the main screen, choose **Practice — after every shot** or **Player 1 — only on my turn**. Existing alignment corrections and radius are reused when the table stays put. Real-game refresh waits for two matching Player 1 timer readings; an unreadable timer waits rather than guessing. The game must remain visible in the foreground browser.

**Auto choose target and route** reads the active practice player's group (Player 1 in real-match mode) from confirmed game badges, or asks for Solids, Stripes, or Open table in the visible group selector. It ranks clear routes by cue re-hit/scratch risk, banks, cut angle, clearance, and distance. Unknown ball IDs are not selected. A manual target overrides the automatic choice until the next scan. This is geometric ranking, not a guaranteed pot or optimized next-shot position.

Ball collisions now resolve their normal at first surface contact instead of using penetrated centers. This fixes a numerical error, but the latest 60.9% recording still fails prediction validation; the trial profile's stopping and power/spin recommendations remain paused. Recordings now include the actual game contact point and any active simulator inputs.

Version 1.8.14 moves the possible cue re-hit notice above the table, below the avatars, so it does not cover balls or shot lines.

Version 1.8.13 fixes a manual cue identity blocking visible-circle/aim-line recovery. Three matching readings can recenter the cue while preserving its number. Automatic power/spin suggestions remain advice and no longer silently change preview settings. The recorded physics trial failed its independent 60% check, so stopping estimates and recommendations are paused for that profile; geometric lines and the live pull meter remain available. See [calibration results](CALIBRATION.md).

Version 1.8.12 fixes the dark route dropdown, names the first ball to hit, and explains the cushion sequence and intended pocket. The selected green route remains fully visible with direction arrows when power preview is enabled. Cyan/red still follow the current game aim; green is the selected geometric suggestion, not a guaranteed outcome.

A separate **Bearpaw - recorded trial** profile fits the four saved power tests, but failed the subsequent independent check. Its stopping estimates are paused. The original profile remains available in the cue selector. See [calibration results](CALIBRATION.md) for measured replay errors.

Version 1.8.11 detects the cue resting on a pocket lip using pixels around the table edge. Choose target ball now works even before the cue is identified, and automatic scanning can recover a missing cue while preserving the chosen target and table calibration. Pocket-lip shots show geometric lines; power/spin stops and recommendations are unavailable at the pocket jaws. Ordinary cushion bounds remain unchanged.

Version 1.8.10 restores missing aim lines when the game's hand graphic displaced the scanned cue marker. Scanning uses a local filled-circle check to separate the ball from the hand. If a connected guideline proves a nearby correction, two matching observations repair only the cue center and regenerate its routes. Manually corrected cue positions and held pulls remain protected; this does not continuously rescan the ball map.

The app starts in Play and returns to Play after Align + scan. **Choose target ball** protects one selection click, keeps marker positions fixed, and returns to Play after release. Full **Edit balls (protected)** is inside **Manual tools / corrections**. The occupancy watcher compares local cloth lighting so an empty bright patch cannot keep a phantom marker alive. Cue detection checks colored pigment before accepting a white face, and automatic cue assignments no longer become permanent manual corrections.

The stable ball-body check from 1.8.8 still corrects shadow-biased blue-ball centers without changing shared radius or table alignment. Saved power and spin estimates are unchanged; recorded power tests are under evaluation.

The identity detector resolves a reported blue 2/10 pair when the stripe faces the camera: it compares broad connected white areas across the ball surface as well as the outer edge. Strong paired appearance evidence takes priority over a conflicting tiny digit reading or stale automatic identity; manual corrections remain protected. Similar or unclear appearances stay uncertain.

Earlier versions used fixed 20-second recordings; 1.8.22 uses the automatic shot recording described above. Saved calibration is unchanged. The newest complete pull recording matches the visible cue travel within about 2.3 percentage points and reaches zero before release. Earlier recordings showed an intermittent return mismatch; this successful run does not establish that every pull is accurate.

The turn-reset safeguard stops a held pull when the game's avatar timer visibly starts a new turn. The previous meter kept counting after a timeout reset the cue. Two matching HUD observations cancel that pull and any pending full-pull measurement, show a release-mouse notice, and require a fresh press. Table alignment, ball markers and saved cue calibration stay unchanged. This check reads only the timer borders while pulling, without rescanning the balls. Unreadable or unsupported HUD layouts cannot confirm a timeout. The bounded pullback control, local recordings and solid/stripe recognition are retained.

The optional, approximate power/spin simulator has saved cue profiles, estimated stops, and timed moving-ball collisions (including re-hits after banks). It starts with the observed Bearpaw Cue stats: Force 3, Aim 4, Spin 5. Other cues and upgrades need their own current stats entered.

Version 1.8.108 fixes repeated same-turn refreshes after slow vision scans. Fresh timer confirmation is still required after gaps, but seeing the same player again does not erase a verified ball map. Companion table binding skips expensive recovery of a hidden cue and still requires independent matching visible balls.
