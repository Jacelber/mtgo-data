# Statistics Specification

## 1. Document purpose

This document defines the authoritative statistical rules for the `mtgo-data` project.

It applies to:

- MTGO Environment Trends;
- Tabletop Major Events sourced from approved Melee tournaments;
- shared statistical utilities;
- generated statistics JSON;
- front-end labels, tooltips, warnings, and quality reports;
- automated tests for statistical behavior.

Do not change a statistical formula only in implementation code.

Intentional formula changes require the Owner's business decision under
GOVERNANCE. Keep the affected specification, producers, consumers, data contract
and compatibility version aligned. Select proof under QUALITY; this document
defines statistical meaning, not a separate authorization or test schedule.

---

## 2. General principles

### 2.1 Constructed focus

Owner decision 2026-10-26: a submitted list containing exactly 60 main-deck cards
and zero sideboard cards is classified as `Unknown` for project data validity,
even when it matches an archetype rule. This applies uniformly to retained MTGO
and Melee lists, including lists not individually named during review. It does
not change the source deck, participant status or match results, and does not
declare the submitted list illegal under tournament rules. Quality disclosures
identify these lists separately from other Unknown classifications. A missing
or unavailable deck remains a separate source state. Main decks above 60 cards
and nonempty sideboards below 15 cards are not rejected by this decision alone.

The project measures Constructed deck performance.

For mixed Draft and Constructed events:

- Draft rounds are excluded from Constructed deck statistics;
- Draft points are excluded from Constructed average-point calculations;
- Draft matches are excluded from Constructed win rates;
- Draft matches are excluded from Constructed matchup matrices;
- overall standings points must not be used as Constructed deck points.

Limited results may be retained as source or contextual data when needed to verify event phases, advancement, or final standings.

### 2.2 Source separation

MTGO and tabletop data must not be combined into one statistic.

Do not combine them for:

- metagame share;
- high-score share;
- conversion;
- average points;
- win rate;
- matchup matrices;
- representative decklists.

Shared formulas may be implemented in common utility code, but their inputs and outputs must preserve the source identity.

### 2.3 Reconstruct from round-level data

For tabletop events, performance statistics should be reconstructed from round-level results whenever possible.

Final standings totals alone are not sufficient because they may include:

- Draft points;
- byes;
- intentional draws;
- awarded wins;
- playoff results;
- penalties;
- unplayed rounds;
- corrections not visible in deck records.

The normalized event data must preserve enough information to explain how each statistic was calculated.

### 2.4 Missing is not zero

Use `null` or an explicit unavailable state when a metric cannot be calculated reliably.

Do not display missing data as zero.

Examples:

- unknown Day 2 cut;
- unavailable round classification;
- missing decklist;
- unverified awarded win;
- unavailable theoretical round count;
- no valid matches.

### 2.5 No silent anomaly removal

Excluded or unresolved records must appear in a quality report.

Examples include:

- unknown round types;
- missing opponents;
- duplicate players;
- incomplete decklists;
- conflicting standings;
- unrecognized match results;
- suspected no-shows;
- suspected awarded wins;
- source totals that do not reconcile.

---

## 3. Core terminology

### 3.1 Deck

A deck is a valid Constructed decklist associated with one tournament player or one MTGO event result.

A deck without a reliable archetype match is classified as `Unknown`.

A missing or unusable decklist is not automatically the same as an `Unknown` archetype. The normalized data must distinguish:

- valid deck classified as a known archetype;
- valid deck classified as `Unknown`;
- missing decklist;
- invalid decklist;
- excluded player.

For Melee event statistics, the opportunity ledger and per-deck audit output
still retain the participant with classification status `unavailable`. This
status carries no archetype or subtype identity. It is not a classification
overlay record and must not increase the `Unknown` count.

### 3.2 Archetype

An archetype is identified by a stable machine-readable archetype ID.

Display names may change without changing the archetype ID.

Statistics must aggregate by archetype ID rather than only by display name.

A classification result may also contain an optional subtype ID and subtype display name. A subtype is a rule-level variant within one parent archetype. Primary metagame, performance, and conversion statistics continue to aggregate by the parent archetype ID. Hierarchical matchup statistics are separately defined in section 11.8, and supplementary hierarchical MTGO range statistics are defined in section 16.3. Subtypes must not split or double-count the parent archetype population.

Introducing subtype detail without a taxonomy change must preserve each deck's
parent archetype and must not split or double-count its population. The initial
legacy migration exposed distinct rule entries within one parent; that completed
migration does not freeze today's approved subtype taxonomy. New taxonomy or
presentation meaning is a business choice in the current task plan, not a
requirement to reopen the compatibility-classifier phase.

The reviewed Standard `leyline-aggro/izzet` identity requires the maintained
four-copy Leyline of Resonance and Slickshot Show-Off core. There is no
non-Leyline Talent-shell alternative for that identity. `izzet-fling` retains
its original higher priority and permits at most one main-deck Leyline of
Resonance, so a Callous Sell-Sword/Talent deck with two or more main-deck
Leylines cannot be selected as Izzet Fling. For Modern Broodscale, Gruul versus
Mono-Green is determined from reviewed red-commitment semantics. Copperline
Gorge and Karplusan Forest are qualifying main-deck red sources. Grove of the
Burnwillows is a reviewed utility-land exception and does not establish Gruul
by itself. A reviewed red spell in either the main deck or sideboard does
establish Gruul; Mono-Green therefore requires neither a qualifying main-deck
red source nor a reviewed red spell anywhere in the submitted 75.

### 3.3 Theoretical round

A theoretical round is a scheduled Constructed Swiss round that a player was expected or eligible to play for the metric’s population.

Theoretical rounds are used to prevent early drops from inflating average points per round.

An unplayed theoretical round caused by an ordinary drop contributes:

- zero points to the numerator;
- one theoretical round to the denominator;
- no match to the win-rate or matchup denominator.

A player who did not qualify for Day 2 is not assigned Day 2 theoretical rounds.

### 3.4 Effective theoretical round

An effective theoretical round is a theoretical round after removing a round from which the player was officially exempt.

The main approved exemption is an official Top 8 lock procedure where a player stops playing and receives an administrative or awarded result.

Do not treat an ordinary drop as an exemption.

### 3.5 Played match

A played match is a real Constructed match with a recognized competitive result.

It does not include:

- bye;
- no-show;
- unplayed drop round;
- administrative result;
- Top 8 lock awarded win;
- unknown result;
- playoff result when calculating primary Swiss statistics;
- intentional draw reported as `0-0-3`.
- a match involving a participant whose event status is `disqualified`.

### 3.6 Match draw

A normal played match draw is a real match that ended drawn, such as a timed match ending with an appropriate game record.

A `0-0-3` intentional draw is treated separately and is not a played match for win-rate or matchup purposes.

---

## 4. Event structures

Every tabletop event must use one of the following structures.

### 4.1 `constructed_day2`

A pure Constructed event with a separate Day 2 field.

Primary scopes:

- Day 1 Constructed;
- Day 2 Constructed;
- Combined Constructed Swiss.

This mode may report Day 2 participation and conversion because advancement is based on the same Constructed competition, subject to event-specific rules.

### 4.2 `constructed_single_stage`

A pure Constructed event without a separate Day 2 field.

Primary scope:

- all Constructed Swiss rounds.

This mode uses a high-score region when an appropriate high-performing population is needed.

### 4.3 `mixed`

An event containing both Draft and Constructed phases.

Examples include Pro Tours and World Championships.

Primary scopes:

- Day 1 Constructed;
- Day 2 Constructed;
- all Constructed Swiss rounds.

For this mode:

- Draft is excluded from deck-performance calculations;
- overall standings score is not a Constructed score;
- overall Day 2 qualification is not a pure deck-performance conversion;
- Day 2 Constructed statistics describe a field selected partly by Draft performance;
- selection-bias warnings are mandatory.

---

## 5. Round classification

Each tabletop round must be assigned a normalized phase. Event stage, round phase, and actual game format are separate dimensions and must not be collapsed into one field.

Allowed primary values are:

- `draft`;
- `constructed`;
- `playoff`;
- `unknown`.

Every round should retain a stage designation when known:

- `day1`;
- `day2`;
- `playoff`;
- `other`.

Every round should also retain its actual game format, such as `limited`, `modern`, or `unknown`. This is necessary when a playoff uses a different format from the event's Constructed Swiss rounds. For example, a Draft Top 8 has stage `playoff`, phase `playoff`, and game format `limited`.

A normalized round should contain or allow derivation of:

- round ID;
- source round name;
- source round number;
- normalized round number;
- stage;
- phase;
- actual game format;
- whether it is Swiss;
- whether it is playoff;
- whether it counts toward each statistical scope.

An `unknown` round must not be included in primary Constructed statistics until reviewed or explicitly configured.

Round assignments should be verifiable through event configuration, official event information, and collected source data.

---

## 6. Result-type handling

Every normalized player-round result must have an explicit result type.

Recommended normalized values include:

- `played_win`;
- `played_loss`;
- `played_draw`;
- `intentional_draw`;
- `bye`;
- `no_show`;
- `drop_unplayed`;
- `awarded_win_top8_lock`;
- `administrative_result`;
- `unknown`;
- `draft_result`;
- `playoff_result`.

Result normalization must use explicit source evidence for each competitor. The
order of competitors in a source array is not evidence of winner or loser. A
played result is valid only when two identified competitors have a consistent
win/loss or draw/draw pair and compatible match points. Ambiguous records remain
`unknown` and are excluded.

Melee source status `Qualified` is not itself a statistical result type. Event
registry Schema 3.1.0 may map a one-participant, three-point `Qualified` record
to either `bye` or `awarded_win_top8_lock` through the reviewed
`advancement.qualified_result_type` field. Without that explicit mapping, the
legacy Schema 3.0.0 behavior recognizes `Qualified` only for an event whose
reviewed advancement configuration enables Top 8 lock handling; otherwise the
result remains unknown. A mapping to `bye` follows the ordinary bye rules in
section 6.5 and must not remove an effective theoretical round.

Event-specific corrections must be stored as reviewed configuration with the
source match ID, complete competitor identities and results, a reason, and
reviewable source URLs. In particular, `awarded_win_top8_lock` must not be
inferred from rank, late-round timing, or an apparent win alone.

### 6.1 Handling matrix

| Result type | Constructed points | Win-rate denominator | Matchup matrix | Theoretical round | Notes |
|---|---:|---:|---:|---:|---|
| Played win | 3 | Yes | Yes | Yes | Real Constructed match |
| Played loss | 0 | Yes | Yes | Yes | Real Constructed match |
| Played draw | 1 | Yes | Yes | Yes | Zero wins; remains in the literal valid-match denominator |
| Intentional draw `0-0-3` | 1 | No | No | Yes | Retain separately |
| Bye | 3 | No | No | Yes | No real opponent |
| No-show | 0 | No | No | Conditional | Must be reviewed |
| Drop/unplayed round | 0 | No | No | Yes | Prevents drop inflation |
| Top 8 lock awarded win | 0 | No | No | No, if verified exemption | Retain original source value |
| Other administrative result | Conditional | No by default | No | Conditional | Requires event-specific review |
| Unknown result | No | No | No | Conditional | Must appear in quality report |
| Draft result | No | No | No | No | Excluded from Constructed stats |
| Playoff result | No for primary Swiss metrics | No for primary Swiss win rate | No for primary matrix | No | May be shown separately |

### 6.2 Real wins and losses

Real Constructed wins and losses count toward:

- Constructed points;
- match win rate;
- matchup matrices;
- actual match count;
- theoretical-round completion.

### 6.3 Normal played draws

A normal played draw counts as:

- one Constructed point;
- one played match;
- a draw in matchup W-L-D records.

For the approved Phase 8 target visible win rate, it contributes zero wins and
remains in the valid-match denominator. The compatibility note in section 10
explains why already-published draw-adjusted outputs are not reinterpreted
until P8-04 completes the versioned migration.

### 6.4 Intentional draws reported as `0-0-3`

A result reported as `0-0-3` is treated as an intentional or unplayed draw.

It counts as:

- one point for average-point calculations;
- one theoretical round.

It does not count toward:

- played match count;
- match win rate;
- matchup matrix.

The output must preserve an intentional-draw count so users can understand how many points came from excluded draws.

Do not silently convert `0-0-3` into a normal played draw.

### 6.5 Byes

A verified bye counts as:

- three points for average-point calculations;
- one theoretical round.

It does not count toward:

- played match count;
- match win rate;
- matchup matrix.

Bye counts must be shown in quality or supporting statistics.

### 6.6 No-shows

A no-show is not a valid played match.

A no-show result must be excluded from:

- win rate;
- matchup matrix.

Whether it uses a theoretical round depends on the player’s event participation and the event structure.

Suspected no-shows must be listed in the quality report and must not be silently classified as ordinary played losses.

### 6.7 Drops

When a player drops before completing all scheduled rounds for the relevant scope:

- completed real matches retain their results;
- scheduled but unplayed rounds contribute zero points;
- scheduled but unplayed rounds remain in the theoretical-round denominator;
- unplayed rounds do not count as matches;
- unplayed rounds do not enter the matchup matrix.

This rule is designed to avoid inflating the average score of decks whose players dropped after poor results.

Example:

A player starts a five-round Constructed phase, loses the first two rounds, and drops.

The player contributes:

- 0 Constructed points;
- 5 theoretical Constructed rounds;
- 2 played matches;
- 2 match losses;
- 3 unplayed drop rounds.

The player’s average points per theoretical round is:

`0 / 5 = 0.00`

The player’s played match win rate is:

`0 / 2 = 0.00`

### 6.8 Top 8 lock awarded wins

Some professional events allow a player who has achieved the required number of match wins to stop playing before the end of Swiss rounds.

The source may display an awarded win or another administrative result for a round that was not played.

A result may be normalized as `awarded_win_top8_lock` only when supported by:

- official event rules or fact sheet;
- round-by-round evidence;
- standings evidence;
- event-specific configuration;
- or another reviewable source.

A verified Top 8 lock awarded win:

- contributes zero Constructed points to performance statistics;
- does not count as a played match;
- does not count toward win rate;
- does not enter the matchup matrix;
- does not count as an effective theoretical round;
- must be counted and displayed separately.

The original source result must remain available in raw or normalized metadata.

Do not infer every late-round win by a highly ranked player to be an awarded win.

### 6.9 Playoffs

For Tabletop events, quarterfinals, semifinals, and finals are excluded from
overview performance statistics and both single-event and combined matchup matrices.

Reasons include:

- very small sample size;
- different pairing structure;
- elimination incentives;
- different time-limit and draw conditions from Swiss rounds;
- insufficient value for the primary archetype matrix.

Playoff results may be shown separately as event context, final placement, or deck detail.

They must not be merged silently into the primary Swiss win rate or matchup matrix.

MTGO matchup matrices retain their source-based coverage: eligible Videre
records include both Swiss and available Top 8 playoff matches. They are not
Swiss-only matrices, and playoff coverage is not guaranteed complete. Their
source note must disclose this inclusion. Tabletop data-quality notes must
disclose playoff exclusion for overview performance and single-event or combined
matrices, while distinguishing final standings, which retain playoff outcomes.

### 6.10 Disqualified participants

A disqualified participant and their source records must remain in the
normalized archive for provenance, standings reconciliation, and review. Their
status must remain explicitly `disqualified`; do not collapse it into an
ordinary drop.

Every match involving a disqualified participant is excluded as a complete
match unit from:

- played-match win-rate samples;
- archetype matchup matrices;
- primary Constructed match-performance counts.

The opponent side of the same match is also excluded. Removing only one side
would break W-L-D conservation and could retain a result affected by the conduct
that caused the disqualification. Original results, points, rounds, opponents,
decklist, and standings remain available as contextual data. The quality output
must report the disqualified participant and the exclusion without treating a
reviewed disqualification as an unknown or blocking source error.

### 6.11 Mixed-event opportunity-ledger contract

Before calculating mixed-event deck or matchup aggregates, construct an
explicit participant-round ledger for the Day 1, Day 2, and combined
Constructed Swiss scopes.

The Day 1 population is the starting field. The Day 2 population contains only
players with actual or official Day 2 Swiss participation evidence. Day 2
Draft records may establish participation but never contribute Constructed
points, opportunities, win rate, or matchup results. A non-qualifier receives
no Day 2 Constructed theoretical rounds.

For every member of a scope, create one opportunity for every scheduled
Constructed Swiss round in that scope. A source match supplies its explicit
per-competitor result and points. A missing round may be synthesized only when
the participant has a reviewed terminal status, or a verified participant-round
configuration explicitly accepts an unplayed zero-point opportunity:

- `dropped` becomes a zero-point `drop_unplayed` opportunity;
- `no_show` becomes a zero-point `no_show` opportunity because Melee treats
  that participant status as terminal for later pairing; synthesized later
  opportunities inherit the terminal cause and do not assert a new absence in
  every round;
- `disqualified` remains an administrative unplayed opportunity and must not
  be relabeled as an ordinary drop;
- an explicitly reviewed participant-round becomes `reviewed_unplayed`: zero
  points within the scheduled theoretical/effective rounds, no source match,
  no opponent, no completed/played match, win-rate result or matchup result.
  This does not change participant status or assert why the round was missed.
  The configuration must name the participant and rounds, explain the decision
  and retain evidence; it cannot replace an existing source match;
- any other missing state fails review rather than being silently counted.

Synthesized `no_show` opportunities remain theoretical zero-point rounds but
are not completed or officially exempt rounds, played matches, win-rate
records, or matchup records. The source participant status stays `no_show` and
must not be rewritten as a voluntary or staff-recorded `dropped` status.

Each row must carry independent point, theoretical-round, effective-round,
win-rate, and matchup inclusion fields. The handling rules in sections
6.1–6.10 determine those fields. In particular, intentional draws and byes may
contribute points without entering match samples, Top 8 lock awards remove one
effective theoretical round, and disqualification exclusion is symmetric for
both sides of every affected match.

The combined scope is a raw-count union of Day 1 and Day 2. Its Constructed
points, theoretical rounds, effective theoretical rounds, match counts, and
special-result counts must reconcile exactly to the two component scopes.

---

## 7. Average points per theoretical round

### 7.1 Purpose

Average points per theoretical round measures point acquisition while limiting distortion from early drops.

It is a deck-performance metric distinct from played match win rate.

### 7.2 General formula

For archetype \(a\):


\[
APPR_a =
\frac{
\sum \text{included Constructed points for decks in } a
}{
\sum \text{effective theoretical Constructed rounds for decks in } a
}
\]

The valid range is normally:

- minimum: `0.00`;
- maximum: `3.00`.

The numerator may include points from:

- played wins;
- played draws;
- intentional draws;
- byes.

The numerator excludes:

- Draft points;
- playoff points;
- unverified administrative results;
- Top 8 lock awarded wins.

### 7.3 Micro-average requirement

Aggregate average points per round must use the total-points divided by total-rounds micro-average.

Do not calculate the simple average of already-calculated event or player averages when denominators differ.

Correct:


\[
\frac{\sum points}{\sum rounds}
\]

Not generally correct:


\[
\frac{\sum player\_averages}{number\_of\_players}
\]

### 7.4 MTGO average points

The current MTGO baseline infers theoretical Swiss rounds from event player count.

For each MTGO deck:

- use the event’s theoretical Swiss round count;
- use the player’s recorded Swiss score;
- treat unplayed rounds after a drop as zero-point theoretical rounds.

For an archetype across multiple events:


\[
MTGO\ APPR_a =
\frac{
\sum recorded\ Swiss\ points
}{
\sum event\ theoretical\ rounds
}
\]

Generalization preserves the applicable Standard business behavior; QUALITY
defines the smallest proof needed for the actual change.

### 7.5 Pure Constructed Day 1 average

For a `constructed_day2` event:


\[
Day1\ APPR_a =
\frac{
Day1\ Constructed\ points_a
}{
Day1\ effective\ theoretical\ Constructed\ rounds_a
}
\]

All valid starting decks are included unless explicitly excluded by data-quality rules.

Ordinary Day 1 drops retain all scheduled Day 1 Constructed rounds in the denominator.

### 7.6 Pure Constructed Day 2 average

Only players who actually qualified for or were officially included in Day 2 belong to the Day 2 population.

For archetype \(a\):


\[
Day2\ APPR_a =
\frac{
Day2\ Constructed\ points_a
}{
Day2\ effective\ theoretical\ Constructed\ rounds_a
}
\]

The denominator includes scheduled Day 2 Constructed rounds for each Day 2 participant, except verified Top 8 lock exemptions.

Ordinary Day 2 drops do not reduce the theoretical denominator.

Day 2 average points must be displayed with:

- Day 2 deck count;
- effective theoretical round count;
- played match count;
- completion rate;
- intentional-draw count;
- bye count;
- Top 8 lock count;
- awarded-win count;
- selection-bias notice when applicable.

Day 2 average points alone is not sufficient to describe Day 2 performance.

### 7.7 Mixed-event Day 1 Constructed average

For a `mixed` event, calculate only the Day 1 Constructed phase.

Example structure:

- Draft rounds 1–3;
- Constructed rounds 4–8.

Only rounds 4–8 belong to Day 1 Constructed statistics.

For archetype \(a\):


\[
Mixed\ Day1\ APPR_a =
\frac{
Day1\ Constructed\ points_a
}{
Day1\ effective\ theoretical\ Constructed\ rounds_a
}
\]

Draft points and the overall Day 1 standings total are excluded.

### 7.8 Mixed-event Day 2 Constructed average

For a mixed event, the Day 2 population has been selected using combined Draft and Constructed performance.

The calculation is:


\[
Mixed\ Day2\ APPR_a =
\frac{
Day2\ Constructed\ points_a
}{
Day2\ effective\ theoretical\ Constructed\ rounds_a
}
\]

This metric describes performance within the qualified field.

It must not be described as an unbiased continuation of the initial field.

The front end must display a notice similar to:

> Day 2 participants were selected using combined event performance, including Draft where applicable. Day 2 Constructed statistics describe the qualified field and may reflect player-selection effects.

### 7.9 Combined Constructed average

Combined Constructed average includes eligible Day 1 and Day 2 Constructed rounds.

For each player:

- include Day 1 Constructed theoretical rounds if the player was in the Day 1 field;
- include Day 2 Constructed theoretical rounds only if the player qualified for or officially participated in Day 2;
- remove verified Top 8 lock exemptions;
- do not assign Day 2 rounds to players who failed to qualify.

For archetype \(a\):


\[
Combined\ APPR_a =
\frac{
Day1\ points_a + Day2\ points_a
}{
Day1\ effective\ rounds_a + Day2\ effective\ rounds_a
}
\]

This is a phase-weighted micro-average.

It must be labeled as a combined qualified-field statistic rather than a statistic in which every starting player had the same opportunity to play every round.

---

## 8. High-score region

### 8.1 Purpose

The high-score region identifies decks finishing strictly above half of the maximum possible points for the applicable theoretical-round scope.

It is used when:

- an event has no separate Day 2 cut;
- a Constructed phase within a mixed event needs an independent performance threshold;
- MTGO events use the existing high-score logic;
- Day 1 or Day 2 phase performance requires a high-performing subset.

### 8.2 Threshold formula

For \(R\) theoretical rounds:


\[
HighScoreThreshold(R) =
3 \times \left(\left\lfloor \frac{R}{2} \right\rfloor + 1\right)
\]

This is equivalent to taking a score strictly above half of the maximum available points and rounding upward to an achievable three-point win tier.

Examples:

| Theoretical rounds | Maximum points | High-score threshold |
|---:|---:|---:|
| 3 | 9 | 6 |
| 4 | 12 | 9 |
| 5 | 15 | 9 |
| 6 | 18 | 12 |
| 7 | 21 | 12 |
| 8 | 24 | 15 |
| 9 | 27 | 15 |
| 10 | 30 | 18 |
| 11 | 33 | 18 |
| 12 | 36 | 21 |

This preserves the existing MTGO Standard threshold behavior.

### 8.3 High-score count

For archetype \(a\):


\[
HighScoreCount_a =
\text{number of decks in archetype } a
\text{ meeting the threshold}
\]

### 8.4 High-score share

High-score share measures representation inside the high-score population:


\[
HighScoreShare_a =
\frac{
HighScoreCount_a
}{
TotalHighScoreDecks
}
\]

This answers:

> What proportion of the high-score field is this archetype?

### 8.5 High-score conversion

High-score conversion measures the proportion of an archetype’s starting decks that reached the high-score region:


\[
HighScoreConversion_a =
\frac{
HighScoreCount_a
}{
InitialDeckCount_a
}
\]

This answers:

> What proportion of this archetype reached the high-score region?

High-score share and high-score conversion must not be confused.

### 8.6 MTGO Top 8 conversion

If MTGO outputs retain Top 8 conversion from the high-score field, label it separately:


\[
Top8ConversionFromHighScore_a =
\frac{
Top8Count_a
}{
HighScoreCount_a
}
\]

Do not use the generic field name `conversion` for multiple formulas in new schemas.

Preferred explicit field names are:

- `high_score_conversion`;
- `top8_conversion_from_high_score`;
- `day2_conversion`.

### 8.7 Mixed-event Day 1 high-score metrics

For a mixed event:

- use Day 1 Constructed points only;
- use Day 1 Constructed theoretical rounds only;
- include all valid starting Constructed decks;
- exclude Draft points.

These metrics provide a Constructed-only high-performing subset without using Draft-influenced Day 2 qualification.

### 8.8 Day 2 high-score metrics

Day 2 high-score performance may be reported for Day 2 participants.

Where effective theoretical rounds differ because of verified Top 8 locks, evaluate each player against the threshold for that player’s effective theoretical rounds.

Day 2 outputs should include:

- Day 2 high-score count;
- Day 2 high-score share;
- Day 2 high-score rate.

The Day 2 high-score rate is:


\[
Day2HighScoreRate_a =
\frac{
Day2HighScoreCount_a
}{
Day2DeckCount_a
}
\]

Use `rate` rather than `conversion` because the population already consists of Day 2 participants.

When effective round counts vary substantially, the output must expose the round-count distribution and display a comparability warning.

### 8.9 Mixed-event combined scope

Do not create a combined high-score count for a mixed event by adding Day 1
and Day 2 high-score decks. Day 2 is a selected population, players have
different opportunities across the two stages, and the same deck may qualify
in both stage-specific regions. P7-05 therefore reports high-score metrics for
Day 1 and Day 2 only. The all-Constructed-Swiss scope retains combined points,
opportunities, completion, and played-match records, but its high-score fields
are unavailable.

---

## 9. Day 2 participation metrics

### 9.1 Pure Constructed events

For a pure Constructed event with a documented Day 2 cut, report:

#### Day 2 deck count


\[
Day2Count_a =
\text{number of Day 2 participants using archetype } a
\]

#### Day 2 metagame share


\[
Day2Share_a =
\frac{
Day2Count_a
}{
TotalDay2Decks
}
\]

#### Day 2 conversion


\[
Day2Conversion_a =
\frac{
Day2Count_a
}{
InitialDeckCount_a
}
\]

These metrics may be used as deck-performance indicators because advancement is based on the same Constructed event, while still acknowledging player-skill and pairing effects.

### 9.2 Mixed events

For a mixed event, Day 2 participation is influenced by both Draft and Constructed performance.

Therefore:

- Day 2 count may be shown;
- Day 2 share may be shown as a description of the qualified field;
- Day 2 participation may be shown as background information;
- Day 2 conversion must not be presented as a pure deck-performance metric;
- the primary deck-performance conversion for Day 1 should use the Day 1 Constructed high-score region.

If a raw Day 2 qualification rate is displayed for context, it must be labeled clearly as mixed-performance qualification and accompanied by a Draft-influence warning.

---

## 10. Match win rate

### 10.0 Implementation status and compatibility boundary

The formulas in this section are the approved target statistical meaning for
the public label `win rate` / `胜率`. P8-04 defines the
versioned target contract, fixture, and migration boundary. Existing generated
outputs and the deployed front end retain the pre-P8 draw-adjusted
compatibility fields. P8-06 adds parallel literal records to every MTGO matrix
cell and adds parent/leaf all-match and non-mirror records. It does not
reinterpret the legacy `win_rate` field in place.

A browser must not reinterpret a legacy percentage. A target record declares
`win_rate_method: "wins_over_valid_matches"`; an output without that declaration
remains governed by its existing Schema and producer behavior.

### 10.0.1 Planned retirement of draw-adjusted compatibility data

The Owner has decided that the draw-adjusted calculation is not
part of the final product contract. P11-09 is skipped so that the project does
not build a new shared API around logic selected for removal. Current generated
documents and Schemas retain their compatibility meaning until the explicit
versioned migration. No individual event is a permanently frozen test answer.

The first Phase 19 compatibility-migration task must remove the draw-adjusted
calculation and obsolete compatibility fields through an explicit Schema
version and generated-data migration. It must not silently reinterpret an
existing field whose published meaning was draw-adjusted. The migration must
update both source products, retained legacy JavaScript, fixtures, validation,
independent rule tests, generic derived-chain checks, and applicable recovery compatibility. Until that
planned migration is complete, existing compatibility fields retain their
current historical meaning and no new consumer may depend on them.

### 10.1 General formula

For valid played matches:


\[
MatchWinRate =
\frac{
Wins
}{
Wins + Losses + Draws
}
\]

Exclude:

- byes;
- intentional draws reported as `0-0-3`;
- no-shows;
- drop/unplayed rounds;
- awarded wins;
- administrative results;
- unknown results;
- Draft matches;
- playoffs from the primary Swiss win rate.

### 10.2 Archetype win rate

For archetype \(a\):


\[
WinRate_a =
\frac{
Wins_a
}{
Wins_a + Losses_a + Draws_a
}
\]

The output must retain:

- wins;
- losses;
- draws;
- valid match count;
- calculated win rate.

Do not store only the final percentage.

Target public rates are decimal fractions rounded to six decimal places. For a
non-empty record, the 95% Wilson interval uses `Wins` as successes and
`Wins + Losses + Draws` as trials, with `z = 1.96`, and rounds each bound to six
decimal places. Empty records use null for both the rate and interval rather
than zero.

### 10.3 All-match and mirror treatment

The primary archetype win rate and primary `overall` value include mirror
matches. A mirror is a valid played match, and normal draws in a mirror remain
visible information under the literal win-rate definition.

The matchup-matrix diagonal displays the real mirror W-L-D record, literal win
rate, confidence interval, and normal sample state. It must not be replaced by
an unavailable dash solely because it is a mirror.

Outputs must additionally retain a non-mirror record and rate as explicit
supporting analysis. Non-mirror is not the only primary visible rate.

Fields should be explicit, for example:

- `non_mirror_record`;
- `non_mirror_win_rate`;
- `all_match_record`;
- `all_match_win_rate`;
- `mirror_match_count`.

The front end should label which rate is displayed.

### 10.4 Day 1 Constructed win rate

Day 1 Constructed win rate uses valid played Constructed matches from Day 1 only.

Advantages:

- reflects the broader initial field;
- reduces Day 2 qualification-selection effects.

Limitations:

- early drops cause non-random missing matches;
- some archetypes may have small samples;
- players who start poorly may contribute fewer actual matches.

Day 1 completion and drop information must be available alongside the rate.

### 10.5 Day 2 Constructed win rate

Day 2 Constructed win rate uses valid played Constructed matches from Day 2 participants only.

It measures performance within the qualified field.

Limitations include:

- qualification selection;
- stronger average player population;
- Draft-influenced selection in mixed events;
- smaller archetype samples;
- Top 8 lock exemptions;
- intentional draws near the end of Swiss.

Day 2 win rate must be displayed with match count and selection-bias context.

### 10.6 All Constructed Swiss win rate

All Constructed Swiss win rate combines valid Day 1 and Day 2 Constructed Swiss matches.

It provides the largest available real-match sample.

It must be calculated from aggregated W-L-D counts:


\[
AllConstructedWinRate =
\frac{
W_{D1} + W_{D2}
}{
W_{D1} + W_{D2} + L_{D1} + L_{D2} + D_{D1} + D_{D2}
}
\]

Do not average the Day 1 and Day 2 percentages.

### 10.7 Default scope

For mixed-format event pages:

- average-point and high-score headline metrics should distinguish Day 1, Day 2, and Combined;
- the primary matchup and overall win-rate view may default to all Constructed Swiss rounds;
- users must be able to switch to Day 1 only and Day 2 only;
- Day 1 win rate should be visible as a comparison;
- the event configuration may override the default if quality checks justify it.

A default-scope override must be recorded in event configuration and explained in generated metadata.

### 10.8 Per-event overview and deck-statistics contract

For the P7-05 mixed-event output, `overview.json` and `decks.json` expose
`day1`, `day2`, and `all_constructed` scopes. Day 1 and Day 2 use their own
participant populations; the combined scope is a micro-aggregation of the
underlying opportunity rows and does not pretend that all starting players had
equal Day 2 access.

P9-04 extends this contract by explicit event structure:

- `constructed_day2` exposes `day1`, `day2`, and `all_constructed`; its
  primary advancement metric is `day2_conversion`, calculated for the Day 2
  field and each parent/subtype as evidenced Day 2 decks divided by the
  corresponding initial deck count. High-score fields are unavailable for
  this structure and it must not inherit the mixed Draft-selection warning.
- `constructed_single_stage` exposes only `all_constructed`; it has no
  fictional Day 1 or Day 2 scope. Its primary advancement metric is
  `high_score_conversion`, using the threshold in section 8 and each deck's
  effective theoretical round count.
- `mixed` retains its existing three scopes, selection-bias warning, stage
  high-score metrics, and byte-compatible output.

Rates are recalculated from their raw denominators. Parent/subtype additive
counts must conserve deck counts, points, theoretical and effective rounds,
played W-L-D participations, and available high-score counts. Existing
draw-adjusted records remain compatibility fields; the nested
`literal_record` continues to declare and calculate
`wins_over_valid_matches`.

Every overview parent row is calculated directly from the participants and
opportunities assigned to that parent. The output also includes an explicit
`Unknown` parent bucket in deck-count, opportunity, point, completion, and
played-record denominators. Unknowns must not be dropped or redistributed.

When an observed parent defines maintained subtypes, its row contains the
complete maintained subtype list in taxonomy order, including zero-observation
subtypes. Each subtype row is calculated directly from participants assigned
to that subtype. Subtype deck counts, points, theoretical rounds, effective
rounds, result counts, and all-match W-L-D records must sum to the parent row.
The parent remains the default view. A parent is marked expandable only when
the maintained taxonomy defines at least two subtypes.

The played records expose raw W-L-D counts, match count, win rate, and a 95%
Wilson interval. Both all-match and non-mirror records are retained; the
non-mirror record excludes opponents assigned to the same displayed identity.
The Phase 8 consumer applies the shared low-sample presentation warning
when the valid-match count is fewer than 20. Consumers must still use the
retained sample size and interval rather than treating the warning as a
reliability gate or treating an unavailable rate as zero.

The participant-level `decks.json` preserves source-published player identity,
standing context, submitted decklist, classification, and the same three
statistical scopes. A disqualified participant's archival deck and official
Constructed point fields remain present as frozen by the opportunity ledger,
while all affected played matches remain excluded from win-rate and later
matchup calculations.

---

## 11. Matchup matrix

### 11.1 Matrix definition

For a row archetype \(A\) against column archetype \(B\), store the result from archetype \(A\)’s perspective:

- wins by \(A\);
- losses by \(A\);
- draws;
- valid match count;
- match win rate.


\[
MatrixWinRate_{A,B} =
\frac{
Wins_{A,B} + 0.5 \times Draws_{A,B}
}{
Wins_{A,B} + Losses_{A,B} + Draws_{A,B}
}
\]

The inverse cell must reconcile:

- \(Wins_{A,B} = Losses_{B,A}\);
- \(Losses_{A,B} = Wins_{B,A}\);
- draws must match;
- valid match counts must match.

### 11.2 Primary exclusions

The primary Tabletop matrix excludes:

- mirrors, unless a mirror cell is shown separately;
- byes;
- `0-0-3` intentional draws;
- no-shows;
- unplayed drop rounds;
- awarded wins;
- administrative results;
- unknown result types;
- Draft;
- playoffs.

### 11.3 Unknown archetypes

Matches involving a valid but unclassified deck must remain available for reconciliation and quality reporting.

The front end may hide the `Unknown` row and column by default, but the generated data should preserve them or preserve equivalent accounting information.

A known archetype’s overall record against an Unknown opponent must not be silently attributed to another archetype.

### 11.4 Scope controls

When data is available, the tabletop matrix should support:

- `all_constructed_swiss`;
- `day1_constructed`;
- `day2_constructed`.

Playoff matches may be provided in a separate contextual dataset but not as a primary matrix scope.

### 11.5 Single-event matrix

A single-event matrix uses only matches from one event.

Every matrix output must identify:

- source;
- format;
- event ID;
- event name;
- scope;
- included rounds;
- excluded result counts;
- generation time;
- schema version.

### 11.6 Multi-event matrix

A multi-event tabletop matrix may combine multiple events only when they are compatible.

Minimum compatibility requirements are:

- same Constructed format;
- same source product;
- supported normalized schema versions;
- compatible round scopes;
- no unresolved event-level round classification;
- events explicitly selected or enabled for consolidation.

Combine underlying counts:


\[
CombinedW = \sum W_i
\]


\[
CombinedL = \sum L_i
\]


\[
CombinedD = \sum D_i
\]

Then calculate:


\[
CombinedWinRate =
\frac{
CombinedW
}{
CombinedW + CombinedL + CombinedD
}
\]

Normal played draws remain in the denominator and do not contribute a
fractional win. This is the same literal `wins_over_valid_matches` method used
by single-event target records.

Do not calculate the simple average of event win-rate percentages.

The output must list every included event ID.

MTGO data must never be included in a tabletop multi-event matrix.

The version `1.0.0` in-memory multi-event result contract admits inputs only
through a version `1.2.0` Tabletop event catalog. Each admitted catalog entry
binds the `all_constructed` matchup Schema and SHA-256, taxonomy Schema and
SHA-256, same source, product, format, and non-blocking quality state. The
catalog also declares one versioned `active_taxonomy` identity, and every
selected event's taxonomy Schema and SHA-256 must equal that active identity.
Pairwise equality between selected events is necessary but is not sufficient:
an equal cohort of stale taxonomy digests fails closed. These fields are
compatibility evidence, not new statistics. Catalog `1.0.0` remains valid for
single-event discovery; catalog `1.1.0` remains valid historical evidence;
neither is eligible for multi-event aggregation.

The maintained publisher derives `active_taxonomy` from the same current
format taxonomy used to rebuild event outputs. After a classifier change,
multi-event eligibility therefore requires regenerated derived classification,
opportunity, statistics, metadata, matchup, and catalog evidence under the new
taxonomy identity. Raw and normalized source facts remain immutable. The
consumer must not downgrade the active taxonomy, silently omit a stale selected
event, or fall back to an older classifier.

The combined result lists each input's catalog-relative metadata and matchup
paths plus the bound Schema versions and digests. It remains an in-memory
consumer contract in Phase 13: no generated combination file or generation
timestamp is required, and `schemas/manifest.json` therefore has no mapping
for it.

The initial cross-structure presentation policy exposes only
`all_constructed` when two or more events are selected. This is the common
scope across `mixed`, `constructed_day2`, and
`constructed_single_stage`. The combined matrix aggregates underlying valid
Constructed Swiss W-L-D counts and does not average event rates.

When exactly one event is selected, the consumer may expose every scope
declared by that event. A single-stage event exposes only `all_constructed`;
the absent Day 1 and Day 2 scopes are omitted rather than presented as empty
data. When multiple events are selected, Day 1 and Day 2 controls may remain
visible as disabled explanatory controls, but they cannot select or retain a
stage-specific scope. Adding a second event while a stage-specific scope is
active switches deterministically to `all_constructed`.

This conservative presentation rule does not assert that compatible Day 1 or
Day 2 raw-count aggregation is mathematically impossible. Enabling such a
multi-event scope later requires a separate reviewed compatibility contract
for event structures, cut rules, missing stages, and selection effects.

### 11.7 Multiple decks or deck changes

If event rules allow a player to use different Constructed decks in different phases, the normalized data must associate each match with the correct deck and archetype.

Do not assign every match automatically to the player’s first or final deck without verification.

If the correct phase-specific deck cannot be determined, affected matches must be excluded and reported.

### 11.8 Hierarchical parent and subtype matchups

The default matchup matrix remains the parent-archetype matrix. A hierarchical
matchup output may additionally allow the row axis and column axis to expand
independently from a parent archetype into its defined subtypes.

The statistical generator must retain each eligible competitor's stable parent
archetype ID and selected subtype ID, when one is selected. It must aggregate
canonical directed W-L-D counts at the most specific selected identity and make
the following views derivable from those counts:

- parent archetype against parent archetype;
- subtype against parent archetype;
- parent archetype against subtype;
- subtype against subtype.

Every displayed rate must be calculated from the summed W-L-D counts using the
formula in section 11.1. Do not average already-calculated parent, subtype, row,
column, event, or time-window percentages.

Collapsing all subtype nodes beneath a parent must reproduce that parent's
parent-level W-L-D counts exactly. Expanding or collapsing either axis must not
change the number of underlying eligible matches, double-count a match, or
change the fully collapsed parent matrix.

A parent archetype with no subtype definitions is a complete non-expandable
node. A classified deck under such a parent correctly has `subtype_id: null`;
this is not a residual or Unknown classification. A parent with exactly one
defined subtype is also non-expandable in the front end, although the generated
data may retain that subtype for audit and future compatibility. Expandability
is determined by the maintained taxonomy, not by how many subtype samples
happen to appear in one time window.

The current Standard and Modern rules contain no classified deck under a parent
that defines subtypes without also selecting one of those subtypes. If that
state appears later, it is a blocking classification or data-quality condition
under the approved no-residual policy. The generator must not silently omit the
deck, attribute it to another subtype, or invent an `Other` or `Unspecified`
subtype.

The explicitly approved Legacy Elves exception also permits direct parent members
(`subtype_id: null`), without inventing a Mono-Green or residual subtype. Its
parent total includes those members and every maintained child. `direct_members`
records the parent-only population separately for conservation; direct members
plus children, rather than children alone, must reproduce parent totals. The
matchup hierarchy retains an archetype leaf alongside its subtype leaves, so
collapsed and expanded parent cells include every match. That leaf is not a
new subtype or public color label. Other families retain the no-residual rule.

Unknown archetypes remain governed by section 11.3. A subtype is never treated
as an unrelated parent archetype.

Standard and Modern use the same shared hierarchical calculation. For the same
admitted input and taxonomy, collapsing subtype cells must reproduce the
parent-level W-L-D counts and derived matchup values. A change to this grouping
or projection needs proof of that relationship; unrelated delivery does not
rerun the completed front-end migration or a fixed Standard baseline.

### 11.9 P7-06 mixed-event matchup contract

The event-level Melee matchup document uses the scope IDs `day1`, `day2`, and
`all_constructed`, with `all_constructed` as the default. Only complete
physical matches for which both opportunity-ledger rows have
`matchup_included: true` and both participants have a classified or explicit
Unknown deck identity enter a matrix. A source-eligible match with a missing or
unavailable decklist on either side remains a trustworthy event-level match but
is excluded from the classification matchup matrix as
`decklist_unavailable`. Each included physical match produces exactly two
directed observations. A one-sided inclusion, non-reciprocal opponent
reference, or non-inverse result is a blocking error.

The canonical matrix level is the complete leaf set derived from the P7-05
event hierarchy. A leaf is a maintained subtype for a subtype-defining parent,
the parent itself when it defines no subtype, or the explicit Unknown node.
All maintained leaves and every row-column cell are emitted even when their
sample is zero. The complete parent matrix is obtained by independently
rolling both leaf axes up to their parents; it is not recalculated from
percentages.

Sibling-subtype matches are non-mirror observations at leaf level but are
parent mirrors after collapse. Consequently, subtype overall records exclude
only the same leaf, while parent overall records exclude the complete parent
diagonal. Parent non-mirror records must reproduce the corresponding P7-05
overview records exactly.

Each cell and overall record contains raw wins, losses, draws, valid-match
count, win rate, and a 95% Wilson interval. A zero-sample rate and interval are
`null`. Existing Tabletop output may retain `low_sample_threshold: null` as a
compatibility field; the Phase 8 consumer applies the shared
presentation value of 20 to both source products. A future generated-contract
migration may publish that value directly, but must preserve the same warning
meaning and source separation.

Excluded physical matches remain counted by reviewed reason for each scope:
bye, intentional draw, no-show, verified Top 8 lock award, administrative
result, disqualified participant, unavailable decklist, or unknown. Draft,
playoffs, and ordinary unplayed scheduled opportunities never become source
matchup matches.

### 11.10 Optional mainstream matchup projection

The front end may apply one default-off mainstream projection to both matchup
axes. Eligibility is determined only at parent-archetype level from an existing
source-appropriate share record:

- MTGO uses the parent `high_score_share` from the range-statistics document
  whose interval matches the active matchup interval;
- Tabletop uses the parent `metagame_share` from the active event and scope
  Overview; and
- a known parent qualifies when its stored share is greater than or equal to
  `0.02`.

High-score share retains the section 8.4 meaning and must not be labeled as an
overall MTGO metagame share. Tabletop metagame share retains the applicable
section 13 scope denominator. The source products must not contribute to or
fall back to one another. Match volume is not a substitute eligibility field.

`Unknown` is excluded from the mainstream projection even when its share meets
the numeric threshold; it remains available in the complete matrix and quality
accounting. When a known parent qualifies, all maintained subtype identities
under that parent remain eligible for ordinary disclosure without applying a
second subtype threshold. The projection intersects the existing exact row
selection on the row axis and independently applies the same qualifying family
set to the column axis. Hidden selections and disclosure state remain intact.

This is a presentation projection only. It does not recalculate or rank
matchups, change any W-L-D count, alter the 20-match warning, create a new
statistic, or change a generated field, Schema, or public path. If the required
share record is unavailable, the consumer must retain the complete matrix and
report a retryable unavailable state rather than infer eligibility from matchup
counts.

---

## 12. Confidence intervals and sample size

### 12.1 Required counts

Every displayed win rate must retain its sample size.

A percentage without a valid match count is incomplete.

### 12.2 Confidence interval

Where confidence intervals are shown, use a 95% Wilson score interval.

Matchup hover, touch and keyboard-focus tooltips show the concise record and
sample count without repeating the full confidence interval or a separate
bottom record panel. Accessible cell labels retain the actual lower and upper
bounds. A displayed half-width does not imply symmetric bounds around the
observed win rate; accessible endpoint text uses the calculated bounds rather
than `win_rate ± half_width`.

The approved target and visible record uses literal wins as successes and
`wins + losses + normal played draws` as trials, as specified in section 10.

An existing draw-adjusted compatibility record instead uses:


\[
effective\ wins = wins + 0.5 \times draws
\]


\[
n = wins + losses + draws
\]

The resulting compatibility interval is an approximation for the half-win
treatment of draws. New consumers must not use this compatibility method;
the calculation and its fields are scheduled for versioned removal in Phase 19.

### 12.3 Low-sample warnings

The Phase 8 display threshold is shared across MTGO and Tabletop matchup
consumers:

- fewer than 20 valid matches: low-sample warning;
- 20 or more valid matches: no warning solely because of sample count.

A warning does not require deleting the statistic and reaching 20 matches does
not imply that the estimate is reliable. The actual sample count and 95%
Wilson interval remain available for interpretation.

The front end should reduce visual certainty rather than pretending the value is precise.

### 12.4 No valid matches

When valid match count is zero:

- win rate must be `null`;
- confidence interval must be `null`;
- the front end must display `N/A` or an equivalent unavailable label;
- do not display `0%`.

---

## 13. Metagame share

### 13.1 Initial metagame share

For archetype \(a\):


\[
InitialMetagameShare_a =
\frac{
InitialDeckCount_a
}{
TotalValidInitialDecks
}
\]

The denominator includes valid classified decks and valid `Unknown` decks unless a generated field explicitly states otherwise.

Missing or invalid decklists must be reported separately.

For Melee, each scope therefore publishes the complete `participant_count`,
the `submitted_deck_count` used as the metagame-share denominator, and the
separate `unavailable_deck_count`. The following conservation rules apply:

```text
submitted_deck_count = known_deck_count + unknown_deck_count
participant_count = submitted_deck_count + unavailable_deck_count
```

Official points and played-result facts for an unavailable participant remain
in event-level opportunity totals. A known or Unknown deck may retain its own
played record against that participant, but the two-sided archetype matchup
matrix excludes the physical match because the opponent has no deck identity.

### 13.2 Day 2 metagame share

For archetype \(a\):


\[
Day2MetagameShare_a =
\frac{
Day2DeckCount_a
}{
TotalValidDay2Decks
}
\]

For mixed events, this describes the qualified field but is not a pure Constructed conversion result.

### 13.3 High-score share

High-score share uses the high-score population as its denominator and must not be labeled simply as metagame share.

---

## 14. Day 2 performance presentation

### 14.1 Day 2 average is necessary but insufficient

Day 2 average points should be displayed, but it must not be used alone.

For each archetype, the Day 2 view should include, where available:

- Day 2 deck count;
- Day 2 field share;
- Day 2 average points per effective theoretical Constructed round;
- Day 2 high-score count;
- Day 2 high-score share;
- Day 2 high-score rate;
- Day 2 non-mirror match win rate;
- Day 2 W-L-D record;
- valid match count;
- effective theoretical round count;
- completed-round rate;
- intentional-draw count;
- bye count;
- Top 8 lock player count;
- awarded-win count;
- confidence interval;
- low-sample warning.

### 14.2 Why multiple metrics are required

Average points and match win rate measure different things.

Average points per theoretical round:

- includes the effect of ordinary drops;
- includes standings points from byes and intentional draws;
- uses scheduled opportunity as the denominator;
- is sensitive to official exemptions.

Match win rate:

- uses only played matches;
- excludes byes and intentional draws;
- is not directly penalized for unplayed drop rounds;
- is more suitable for matchup analysis.

High-score rate:

- measures how often a Day 2 deck reached a strong Day 2 point result;
- may be sensitive to varying effective round counts.

These metrics must be interpreted together.

### 14.3 Top 8 lock reporting

When Top 8 lock rules affect Day 2:

- show the number of affected players;
- show the number of exempted rounds;
- show the number of source-reported awarded wins;
- exclude those wins from played-match statistics;
- exclude verified exempted rounds from effective theoretical rounds;
- include an event-level explanatory note.

If lock status is uncertain, do not silently apply the exemption.

---

## 15. Drop and coverage diagnostics

### 15.1 Purpose

Day 1-only statistics can be affected by early drops.

Day 1 plus Day 2 statistics can be affected by qualification selection.

The system must expose diagnostics for both forms of bias rather than claiming that one scope is unbiased.

### 15.2 Completion rate

For a population:


\[
CompletionRate =
\frac{
CompletedOrOfficiallyExemptTheoreticalRounds
}{
ScheduledTheoreticalRounds
}
\]

The output should also retain:

- theoretical rounds;
- played matches;
- intentional draws;
- byes;
- exempted rounds;
- unplayed drop rounds.

### 15.3 Archetype-level completion

Completion diagnostics should be available per archetype when sample size permits.

This helps identify whether one archetype’s Day 1 match sample is unusually affected by early drops.

### 15.4 Drop distribution

Quality or supporting output should record:

- number of players dropping;
- round after which they dropped;
- record at drop when available;
- archetype;
- number of unplayed theoretical rounds.

### 15.5 Phase comparison

For each archetype with sufficient samples, the system should retain:

- Day 1 win rate;
- Day 2 win rate;
- all Constructed Swiss win rate;
- difference between Day 1 and all-Constructed rate;
- difference between Day 1 and Day 2 rate.

A large difference should produce a contextual warning, not an automatic claim of causation.

The initial recommended difference warning is five percentage points when both compared samples meet the configured minimum.

---

## 16. MTGO-specific statistics

### 16.1 Time ranges

MTGO statistics are aggregated over complete event-date ranges such as:

- 1 week;
- 4 weeks;
- 12 weeks;
- 36 weeks when retained by the existing product.

The exact available ranges must be listed in generated index data rather than assumed only by the front end.

### 16.2 Latest complete week

The existing Standard implementation identifies a latest complete calendar week.

Format-parameterized consumers preserve this meaning; affected proof follows QUALITY.

### 16.3 Hierarchical range statistics

Every MTGO rolling-range document continues to use parent archetypes as its
primary, default aggregation. When an observed parent defines maintained
subtypes, its statistics row additionally contains the complete maintained
subtype list in taxonomy order. A parent with no maintained subtype definitions
has no subtype collection.

Each subtype row is calculated directly from the deck records assigned to that
subtype. It must contain:

- stable subtype ID, parent ID, and display name;
- deck count and its share of the parent count;
- high-score count and share of the range-wide high-score population;
- Top 8 count and share of the range-wide Top 8 population;
- conversion, using that subtype's Top 8 count divided by its high-score count;
- average points per theoretical round from that subtype's own records;
- average construction deviation from that subtype's own four-week base.

Do not derive subtype rates by apportioning a parent rate or by averaging
already-calculated percentages. For each parent, subtype deck, high-score, and
Top 8 counts must sum exactly to the parent counts. A maintained subtype with no
records in the selected range remains present with zero counts and null
sample-dependent rates. This makes taxonomy membership and expandability
independent of short-lived event volume.

The parent row remains authoritative. For the same input and approved taxonomy,
adding subtype detail must preserve parent totals, Unknown handling, thresholds,
range dates and ranking. Compare those meanings when their calculation changes;
new data or approved taxonomy changes need not reproduce Phase 6 output bytes.

### 16.4 Average deck and deviation

Average decklists, representative decklists, Core/Flex classification, construction deviation, and recent construction change are MTGO product features.

These calculations are not automatically required for tabletop event pages.

Construction vectors use the shared card-entity identity and known printed-name
aliases used by the classifier. A split, modal, or adventure card contributes
its quantity once as one entity; aliases in the same deck are summed before
calculating means and per-deck appearance rates. Classification-only casting
exceptions do not remove cards from construction vectors. Unrecognized names
retain their quantities under their submitted name rather than disappearing.
Exact deck display and record fingerprints retain their existing source-name
contract; construction identity is not a migration of deck IDs.

For registered ordered pairs of card faces, complete front/back spellings with
one or two separating slashes and surrounding whitespace resolve to the same
entity. Exact registered names take precedence. Unknown, mismatched, reversed,
or ambiguous pairs remain unresolved; slashes inside a card name are not
globally removed or split. Runtime identity and offline fact selection use the
same pair-matching rule.

Current rolling catalogs, ranges, representative-deck documents, and Top 8
indexes, weeks and comparison bases carry `construction_digest`. It binds the
construction identity contract, card facts, aliases and basic-land comparison
policy independently of `classifier_digest`. Legacy documents without this
field remain readable as legacy construction results; regenerable current
statistics require the current digest. Accepted Landing snapshots and editorial
archives retain their bound historical context unless explicitly restated.

Construction-comparison vectors treat each ordinary basic land and its
Snow-Covered printing as the same card: Plains, Island, Swamp, Mountain,
Forest, and Wastes each absorb the corresponding Snow-Covered quantity. This
applies to average decklists, Core/Flex classification, construction deviation,
card differences, and recent construction change. Exact submitted decklists,
display card names, source links, and deck fingerprints retain the submitted
printing. A future snow-specific archetype must use an explicit snow payoff or
other reviewed semantic marker instead of relying on the basic-land printing.

An intentional formula change must specify the old and new meaning and preserve
the applicable compatibility contract. Validate the changed calculation against
independently calculable inputs and affected results; completion of a historical
Standard baseline phase is not a prerequisite.

For a parent with maintained subtypes, each subtype's representative deck,
average deck, Core/Flex list, deviation, and recent construction change are
recalculated from that subtype's own records. The same four-week base,
minimum-sample threshold, and formulas used by the parent calculation apply
independently to each subtype. A subtype below the base threshold may still
publish its best observed deck, but its average-deck sample is zero and its
base-dependent values remain unavailable. A zero-observation subtype publishes
no best deck and an empty average-deck state.

### 16.5 Landing screening and frozen Pickup history

Landing screening is an MTGO-specific private candidate and known-archetype
capability. It supplies the reviewed new-deck and new-technology section inside
Landing and has no standalone user-facing product, command, capability, or
public catalog.

Owner-approved rows and localized copy enter the private versioned Landing
review source. The current Landing and selected feature-history week are then
generated together from that source. A machine candidate cannot substitute for
explicit human review.

Existing Pickup week Schema `1.0.0` and `1.1.0` documents remain valid frozen
history and rollback evidence. They are not generated, modified, or read by
the active Landing producer.

It must not be applied automatically to isolated tabletop events.

### 16.6 MTGO matchup source

MTGO matchup data may come from a different collection mechanism than MTGO decklist and standings data.

The generated metadata must identify the source and coverage of matchup records.

Do not imply complete match coverage when only a subset is available.

For a format with hierarchical matchup data, metadata must report:

- the matchup source name;
- the number of admitted official events;
- the number with and without stored matchup archives;
- the stored matchup archives within the explicit approved official-event set;
- zero archives outside that set in public metadata. Retained archives outside
  the set remain available to private diagnostics, not public coverage counts.

These are coverage diagnostics, not estimates of unobserved match results. A
format metadata document must use a null Pickup catalog reference. Candidate
files are private review inputs, not public statistics.

For MTGO reviewed publication, every event-dependent public producer uses the
same explicit per-format data-admission set. The existing formulas, Unknown
policy, rankings and classifier rules are unchanged. Collection, private full
classification review and same-format classifier-impact analysis may read all
retained official events; their population is not the public statistics
population. Data acceptance and Weekly completion are separate facts, and
accepted Landing may remain on its earlier week while reviewed data advances.

Landing known-state and screening remain parent-archetype based. Stable parent IDs determine
whether an archetype is already known, while subtype ID and display name may be
retained as informational review fields. Subtypes do not split the base pack,
the existing/new decision, or the screening population.

Candidate generation remains timely: it runs as soon as a Monday-through-
Sunday week has ended and does not wait for that week to become sealed. Each
candidate records the source event IDs used to generate it. During the
following seven-day provisional window, an additive late-event arrival
regenerates an unreviewed candidate. A candidate containing an approval or a
non-empty reviewer comment is not overwritten; it is retained and reported for
human re-review. Landing content and known-archetype changes retain the relevant Owner business judgment under GOVERNANCE.

### 16.7 Phase 8 MTGO source-completeness contracts

Phase 8 must expose two separate completeness products. They must not be merged
or presented as general confidence in all MTGO statistics.

MTGO matchup-source completeness uses formula version
`videre-range-coverage-v1`. For the selected closed interval:

\[
ExpectedEvents =
AvailableEvents + DeferredEvents + MissingEvents
\]

\[
MatchupCompleteness =
\frac{AvailableEvents}{ExpectedEvents}
\]

An available event has a usable approved matchup archive. A deferred event is
an admitted event whose source is known to be temporarily incomplete and is
eligible for retry. A missing event is admitted but has no usable archive and
is not currently deferred. Excluded events are retained as diagnostics but do
not enter either numerator or denominator. If the admitted expected population
cannot be established or is empty, the rate is unavailable, not zero.

The output must retain:

- expected or admitted official events in the selected interval;
- events with a usable approved matchup archive;
- missing, deferred, and excluded events;
- the raw numerator and denominator;
- the resulting rate or an explicit unavailable state;
- source and formula version.

MTGO high-score decklist completeness uses formula version
`mtgo-high-score-binomial-v1`. It is an explicit model estimate, not a claim
that tournament pairings are independent.

For each eligible event, infer its Swiss round count \(R\) from the existing
reviewed MTGO player-count-to-round table. Let \(T\) be the existing event
high-score threshold in match points and let \(k\) be the minimum decisive-win
count that reaches that threshold. Under the documented fair, decisive,
independent-match model:

\[
ExpectedHighScoreDecklists_e =
N_e \sum_{w=k_e}^{R_e}
\binom{R_e}{w} \left(\frac{1}{2}\right)^{R_e}
\]

where \(N_e\) is the event player count. Keep each event expectation unrounded,
then sum:

\[
ExpectedHighScoreDecklists =
\sum_e ExpectedHighScoreDecklists_e
\]

\[
HighScoreDecklistCompleteness =
\min\left(
\frac{ObservedUsableHighScoreDecklists}
{ExpectedHighScoreDecklists},
1
\right)
\]

The displayed expected count is the summed raw expectation rounded to the
nearest integer with halves rounded up. The displayed rate is rounded to six
decimal places. `exceeds_model` is true when the observed count is greater than
the raw expectation even though the displayed completeness rate is capped at
one.

An event is unsupported, excluded from both observed and expected totals, and
reported explicitly if it lacks a valid player count, a reviewed round model,
the applicable Swiss high-score threshold, or the Swiss-score evidence needed
to identify observed high-score decklists. Unsupported events never contribute
an assumed zero. If no eligible event remains, the result is unavailable.

Official MTGO playoff archives have a stricter source-admission boundary.
Before a newly fetched event may be normalized, stored, or added to the fetched
ledger, every published deck must have one matching standing with a positive
Swiss rank and non-negative Swiss score and one matching positive final rank.
All three source collections must use non-empty, unique player identifiers.
Temporarily absent records or values use the bounded retry and publication
grace policy; invalid types, values, or duplicate identities are structural
failures.

This admission rule prevents new unsupported archives. The two known retained
legacy defects (`12847150` and `12844304`) were repaired from validated official
source payloads in `P8-REPAIR-MTGO-EVENTS-12847150-12844304`. The repair
preserved event identity, format, player identities, final ranks, and deck
contents while restoring the missing Swiss evidence.

Statistical consumption is now fail closed. Every retained player consumed by
the MTGO statistics generator must have a non-negative integer Swiss score and
a positive integer final rank. Missing or invalid evidence is an error and must
not be coerced to zero or a fallback placement. This condition applies to the
records consumed by the affected generation. An invalid consumed record prevents
that result from being presented as valid; an unrelated retained archive does
not require a full-corpus audit before generation or publication.

The output must retain:

- the reviewed theoretical high-score decklist count derived from eligible
  event round and participant structures;
- the observed usable high-score decklist count;
- unsupported or indeterminate events;
- the raw numerator and denominator;
- the resulting rate or an explicit unavailable state;
- source and formula version.

Both completeness outputs retain their formula version, interval, raw counts,
event identities, exclusions or unsupported reasons, rate, and unavailable
reason. The browser must never estimate either denominator.

P8-06 publishes one range document for each configured 1-, 4-, 12-, and
36-week interval at:

```text
stats/<format>/mtgo/completeness/<weeks>w.json
```

The catalog is:

```text
stats/<format>/mtgo/completeness/index.json
```

The catalog and range documents are generated for Standard and Modern under
the `completeness_reporting` capability. MTGO metadata exposes them through
`completeness_catalog`.

The current Videre fetch layer has no durable deferred-event ledger.
Accordingly, production completeness does not infer `deferred` from a missing
archive. An admitted event without a usable non-empty archive is `missing`
unless a future reviewed source-status record supplies explicit temporary
incompleteness evidence. This keeps the rate reproducible and prevents an
unverified absence from being removed from the denominator.

An exhausted bounded retry for a retryable Videre HTTP response, timeout, or
transport failure is a source-availability warning, not a reason to suppress
unrelated MTGO product updates. The affected event produces no new matchup
archive, remains in the admitted population, and is therefore reported as
`missing` by the generated completeness document. Matchup statistics use only
usable retained archives and must not synthesize zero-match records for the
missing event. The remaining official-event, metagame, high-score, Top 8,
Landing screening, metadata, catalog, and completeness outputs may continue through
candidate validation and publication.

This degradation rule is narrow. A non-retryable HTTP response, malformed JSON
or response structure, invalid event identity, local storage failure, or other
unclassified exception remains fatal. Such failures must stop publication
rather than being relabeled as third-party unavailability.

P8-06 also adds `literal_record` to every MTGO parent and leaf matrix cell.
Each range document exposes `parent_match_records` and `leaf_match_records`;
each identity record contains `all_matches`, `non_mirror`, and the physical
`mirror_match_count`. The existing `parent_overall`, `leaf_overall`, Standard
name aliases, and their draw-adjusted compatibility fields were retained while
the production front end migrated in P8-09. The front end now consumes literal
records; the old fields remain only until their versioned Phase 19
removal.

### 16.8 Weekly MTGO Top 8 decklist presentation data

The weekly Top 8 product groups admitted MTGO events by complete Monday-through-
Sunday weeks. Every admitted event in that week contributes ranks 1 through 8
exactly once. It must preserve event identity, date, finish, player count,
stable parent and subtype identity, source provenance, and explicit missing-
deck states. A missing deck remains a ranked placeholder with null identity,
exact deck, and comparison values; it must not be omitted or silently replaced.

Selecting one entry displays the exact event deck, not a representative deck.
If the selected identity belongs to a subtype-defining parent, its deviation
and comparison average use that subtype's independently calculated construction
base under section 16.4. A parent with no maintained subtype uses its parent
base. The weekly product must not create a cross-subtype average or reclassify a
deck in browser code.

P8-05 formalizes this product as
`stats/<format>/mtgo/top8/YYYY-Www.json`, with discovery through
`stats/<format>/mtgo/top8/index.json`. P8-07 extends the producer with one
`YYYY-Www-bases.json` companion for each retained weekly document.
Every available placement embeds the exact main deck and sideboard, carries a
stable identity, and references the companion base whose `base_period_end`
equals the selected week's Sunday. Where the four-week minimum sample exists,
the producer also emits deviation and card differences using the section 16.4
formula. Where it does not, `base_status` is `unavailable` and deviation fields
are null rather than inferred.

The catalog accumulates complete weeks from the first safely established
historical baseline, 2026-W30. A complete week is `provisional` for the next
seven calendar days and becomes `sealed` on the following Monday. During that
window, regeneration may add newly discovered event IDs. After sealing, event
membership is fixed. In both states, every retained event ID, date, rank,
player, player count, exact main deck, exact sideboard, and explicit missing-
deck state is immutable source evidence; a removal or source-fact change fails
closed.

Classification identity, subtype display, comparison-base membership,
average deck, deviation, and card differences are derived values. Every Top 8
generation rebuilds all indexed weeks and their companion bases with the
current classifier rather than treating an older derived result as authority.
Each week, base, and index records the same classifier digest, which binds the
classifier engine contract, normalized rules, and semantic-feature manifest.
Identical source facts, classifier digest and construction digest must produce
identical week and base bytes. A different classifier or construction digest
permits and requires the corresponding derived restatement while
source facts remain unchanged. The old-to-new classification and base diff is
an impact report for review, not a zero-difference acceptance gate. The catalog
exposes `status`, `provisional_through`, and `seal_on`; those fields govern only
event membership and source-fact retention.

### 16.9 Public classifier binding

Every classification-dependent MTGO public family must identify the exact
classifier that produced it. The canonical digest covers the classifier engine
contract, normalized format rules, and semantic-feature manifest. The same
format digest is required on:

- the rolling-statistics catalog and every indexed range document;
- every indexed representative-deck document;
- the matchup catalog and every indexed matchup range;
- the maintained parent/subtype hierarchy catalog; and
- the Top 8 index and every indexed week and comparison base.

For one format and publication subject, these bindings must equal the digest of
the current rules, and the statistics, matchup, and Top 8 catalogs must identify
the same latest complete week. A classifier change does not update an already
generated statistic merely because the browser can load the new rule or name
contract. All affected derived families must be regenerated atomically from the
retained source inputs. Weekly readiness fails closed on a missing, stale, or
mixed binding before Top 8, color, representative-card, or Landing review can
continue.

Completeness documents are excluded because they measure source availability
rather than classified identities. A previously admitted Landing may remain on
its older explicitly reviewed week until the next Landing review is complete;
it must not be silently restated as part of classifier-baseline recovery.

---

## 17. Tabletop per-event outputs

Each tabletop event should generate enough information for the following logical outputs.

### 17.1 Event metadata

Includes:

- event ID;
- event name;
- format;
- source URL;
- event structure;
- event dates;
- scheduled rounds;
- phase assignments;
- advancement information;
- fetch time;
- generation time;
- schema version.

### 17.2 Overview

Includes:

- deck counts;
- metagame shares;
- average-point metrics;
- high-score metrics;
- Day 2 metrics;
- win-rate metrics;
- sample sizes;
- exclusion counts;
- warnings.

P8-07 preserves the existing draw-adjusted overview records as compatibility
data and adds `literal_record` to each all-match and non-mirror record. The
literal method is wins divided by wins, losses, and normal played draws. The
production front end now uses that literal method; the approved plan schedules the
draw-adjusted compatibility records for versioned Phase 19 removal.

### 17.3 Deck data

Includes:

- player;
- archetype ID;
- display archetype;
- decklist;
- standings context;
- phase participation;
- relevant records.

### 17.4 Matchup data

Includes:

- scope;
- included events;
- matrix W-L-D counts;
- win rates;
- confidence intervals;
- sample warnings;
- excluded result counts.

### 17.5 Quality data

Includes:

- source record totals;
- missing decklists;
- Unknown classifications;
- classification conflicts;
- unknown rounds;
- unknown results;
- no-shows;
- byes;
- intentional draws;
- drops;
- awarded wins;
- reconciliation failures;
- blocking and non-blocking warnings.

---

## 18. Rounding and output precision

### 18.1 Stored values

Generated JSON should preserve enough precision for recalculation and display.

Recommended storage:

- counts as integers;
- rates as decimal fractions from `0` to `1`;
- average points as numeric values from `0` to `3`;
- confidence bounds as decimal fractions;
- raw numerator and denominator fields alongside calculated values.

### 18.2 Display values

Recommended front-end display:

- metagame and conversion rates: one decimal percentage point;
- win rates: one decimal percentage point;
- average points per round: two decimal places;
- confidence intervals: one decimal percentage point;
- counts: integers.

Example:

- stored win rate: `0.5346`;
- displayed win rate: `53.5%`.

### 18.3 Calculation order

Do not round intermediate W-L-D counts, point totals, or denominators.

Round only the final stored or displayed calculated value according to the output contract.

---

## 19. Event data-quality conditions

An event must not be silently published as complete when primary statistics cannot be trusted.

Potential blocking conditions include:

- event not present in whitelist;
- format mismatch;
- missing event structure;
- substantial unresolved round classification;
- missing primary standings;
- match rows that cannot be associated with players;
- duplicate identities that materially affect results;
- decklist coverage below an approved threshold;
- unresolved result types affecting primary statistics;
- failure to reconcile matchup cells;
- JSON Schema failure.

Non-blocking warnings may include:

- small samples;
- limited Day 2 population;
- a small number of Unknown decks;
- confirmed byes;
- confirmed intentional draws;
- confirmed drops;
- verified Top 8 lock exemptions.

Blocking thresholds must be configurable and documented.

For the Phase 5 normalized-event boundary, the following deterministic checks
apply before any classification or statistical output exists:

- the event must be explicitly enabled and verified in the whitelist;
- the normalized event must pass its versioned JSON Schema before and after
  quality assessment;
- reviewed metadata, raw-artifact integrity digests, stable identities, and all
  cross-record references must reconcile;
- match result semantics and Constructed/matchup eligibility must agree with the
  reviewed round phase, actual format, Swiss flag, and per-competitor result;
- at least one verified played match must belong to the configured Constructed
  Swiss scope;
- any unresolved or blocking issue makes the event non-publishable.

A missing or unavailable decklist is a non-blocking warning at this ingestion
boundary. It does not make a match result untrustworthy by itself. This rule
does not establish a decklist-coverage threshold for later classification or
public statistics; that coverage threshold remains unresolved. The matchup
sample presentation warning is: the Phase 8
consumer warns below 20 valid matches without treating the threshold as a
reliability or publication gate.

---

## 20. Proving statistical meaning

The formulas and independently calculable examples above define correct results.
QUALITY selects affected result checks and mechanism tests. Ordinary data updates
do not rerun all statistical mechanisms, and legitimate new data does not need
to reproduce historical Standard output bytes.

## 21. Interpretation requirements

The front end and generated metadata must avoid misleading labels.

Use explicit labels such as:

- Initial metagame share;
- High-score share;
- High-score conversion;
- Day 2 field share;
- Day 2 conversion;
- Day 1 Constructed average points;
- Day 2 Constructed average points;
- Combined Constructed average points;
- Day 1 Constructed win rate;
- Day 2 Constructed win rate;
- All Constructed Swiss win rate;
- Non-mirror win rate.

Do not use a generic label such as `conversion` when multiple conversion denominators exist.

Do not describe:

- mixed-event Day 2 qualification as pure deck conversion;
- awarded wins as played match wins;
- byes as matchup wins;
- intentional draws as played match draws;
- missing values as zero;
- a low-sample percentage as conclusive;
- combined Day 1 and Day 2 data as free from selection bias.

---

## 22. Approved default presentation

### 22.1 Pure Constructed with Day 2

Default overview should show:

- initial metagame;
- Day 1 performance;
- Day 2 participation and conversion;
- Day 2 performance;
- Combined Constructed performance;
- quality and sample warnings.

Default matchup scope may use all Constructed Swiss rounds, with Day 1 and Day 2 switches.

### 22.2 Pure Constructed without Day 2

Default overview should show:

- initial metagame;
- average points per theoretical round;
- high-score count;
- high-score share;
- high-score conversion;
- overall Constructed win rate;
- quality and sample warnings.

### 22.3 Mixed events

Default overview should separate:

- Day 1 Constructed;
- Day 2 Constructed;
- Combined Constructed.

For mixed events:

- Day 1 high-score performance is the primary Constructed-only advancement-style metric;
- Day 2 statistics describe the selected qualified field;
- Day 2 average must be accompanied by Day 2 win rate, high-score rate, sample size, completion, and Top 8 lock information;
- all Constructed Swiss may be the default matchup scope;
- Day 1-only and Day 2-only switches are required;
- a selection-bias notice is required.

---

## 23. Unresolved implementation details

The following may be finalized during implementation without changing the approved statistical principles:

- exact low-sample visual style;
- exact configurable decklist-coverage blocking threshold;
- exact wording of front-end tooltips;
- whether confidence intervals are displayed directly in every table cell or in details;
- how hidden `Unknown` matrix rows are exposed to users;
- event-specific detection method for Top 8 lock results;
- event-specific handling of unusual administrative penalties.

Record a resolved meaning in this specification and its applicable configuration; QUALITY defines affected proof.

Implementation details must not contradict the formulas and exclusions in this document.

---

## 24. MTGO weekly Landing semantics

### 24.1 Comparable populations

Landing uses the latest complete Monday-through-Sunday MTGO week. The current
week, immediately previous complete week, and previous four complete weeks
must be classified in one reproducible run with the same rule set and recorded
rule digest. If any required population is unavailable or not comparable, the
current environment may be shown but no change fact may be emitted.

For every period, archetype high-score share uses the high-score population
defined in section 8.4. The denominator includes classified and valid
`Unknown` high-score decks. The four-week reference share is calculated from
aggregated raw counts:

\[
FourWeekHighScoreShare_a =
\frac{\sum HighScoreCount_{a,w}}{\sum TotalHighScoreDecks_w}
\]

It is not the arithmetic mean of four weekly percentages.

### 24.2 Environment list

The Landing environment list contains every classified parent archetype whose
current-week high-score share is at least `0.03`. It does not split or
double-count maintained subtypes. Each row retains current-week, previous-week,
and previous-four-week high-score raw counts, denominators, and shares. Current
Top 8 count and share are supporting values only.

Classified high-score decks below the threshold are represented as an explicit
`other_classified` residual. `Unknown` remains a separate quality value and is
never folded into that residual. The composition graphic and the environment
list must use the same current-week archetype set.

### 24.3 High-score-share movement

`share_move` is the ordinary machine high-score-share movement fact. It is
eligible when a maintained known parent archetype's current-week share differs
from its previous-four-week aggregated share by at least `0.05`, meaning five
percentage points rather than five percent relative change. The fact records
both raw populations, both shares, signed `delta_pp`, and direction.

A maintained known archetype that existed before the comparison period, has no
previous-four-week high-score record, has a current Top 8 result, and reaches a
current share of at least `0.03` is an upward `share_move` with a return state;
it is not a new deck. A maintained known archetype with a previous-four-week
share of at least `0.05` and no current high-score record is an `exit` and must
be described as not observed in the current week rather than proven to have
left the environment.

There is no separate public `notable` flag or two-percentage-point threshold.
No Landing movement is described as statistically significant.

### 24.4 Landing feature screening

Landing screening starts from every exact rank-one-through-eight deck in the target
week. It has no fallback for events that publish fewer than eight ranks, and it
does not deduplicate the complete review population before applying a route.
The machine may nominate a deck through five independent routes:

1. post-ban continuation, which is Owner-only and is reviewed from the complete
   Top 8 pool without machine inference;
2. the five-percentage-point share increase or three-percent return defined in
   section 24.3;
3. use of at least one frozen new-to-Magic card in the main deck or sideboard
   during the release week containing its official Arena release date or the
   immediately following week;
4. a strategic parent identity absent from known state and all explicit
   continuity aliases, for which one Top 8 result is sufficient; or
5. the construction shift defined in section 24.5.

A release manifest excludes reprints, basic lands, and alternate treatments.
New-card candidates are grouped by stable parent and exact new-card package;
different packages may retain different representatives. Within one package,
the representative is chosen by better rank, larger event, then later result;
new-card count and copy quantity remain evidence only. A new-archetype route
means a new strategic parent, not a display-name, stable-ID, color-label, or
classification migration. Each route keeps its own representative before exact
event-deck candidates are merged, so one deck may carry several reasons while
different decks for different reasons remain separate.

Landing does not derive a statistical `new_entry` fact from weekly share. A
public new deck exists only when the format-scoped Landing review process
classifies it as new against maintained known-archetype state and a human
reviewer approves it. Without an approved new-deck feature item, Landing has no
new-deck item. A returning known archetype remains a `share_move` as defined in
section 24.3. Machine screening and evidence are drafts: the Owner may select
any exact Top 8 deck, reject every candidate, and replace, delete, or completely
rewrite the proposed category, conclusion, ordering, cards, and copy.

### 24.5 Subtype construction shift

`build_shift` uses a maintained `(parent_id, subtype_id)` comparison when that
parent has maintained subtypes. A parent with no maintained subtypes instead
uses its parent identity as the comparison unit. A deck missing an identity
required by its parent does not silently fall back. Compare a concrete current-
week Top 8 main deck against the mean main-deck vector from the previous four
complete weeks for that comparison identity. The reference requires at least
eight classified decks. The existing weighted-L1 absolute construction-
deviation formula and 0-100 scale remain unchanged.

A comparison identity is eligible when at least one current-week Top 8 deck has
a construction-deviation score of at least `20`. One Top 8 result is
sufficient. If multiple decks qualify for the same identity and week, the
highest-deviation deck is the representative candidate and all supporting Top
8 evidence is retained. Missing required subtype identity, insufficient
history, or an incomparable rule version makes the fact unavailable rather
than zero.

This fact may supply a private weekly summary candidate. Publication as a curated
new-technology feature remains separately human-approved through the Landing
review boundary.

### 24.6 Summary candidates, human final, and feature limits

The Landing producer retains every threshold-eligible `share_move`, `exit`, and
`build_shift` machine fact; it does not truncate them to a presentation count.
It separately reads every reviewed row and exact localized copy from the
private Landing review week. A reviewed deck is one review input
with all of its reason tags, so a deck tagged for both `return` and `new_card`
is not duplicated. Post-ban continuation remains Owner-only and is not
machine-inferred. Every private review input has a deterministic ID and stays
outside Pages.

The public weekly summary contains only zero or more explicitly reviewed human-
final rows. There is no machine or five-item publication ceiling. A human row
may reference zero, one, or multiple private review-input IDs for provenance,
but the Owner may merge, delete, replace, completely rewrite, or add content
unrelated to every machine or screening input. Separately, the producer
builds a deterministic link catalog from every exact current-week Top 8 deck.
A human row selects zero, one, or multiple catalog entries by placing the exact
`deck:<20-hex deck ID>` token at the desired position in each non-empty
localized final text. The selected token set must match across Chinese and
English. The producer derives link order from token occurrence, generates the
localized `<archetype> · <player> · <rank>` displays, and resolves every token
to its validated event, rank, deck, fingerprint, player, archetype, and start-
time identity. Review-input IDs, review inputs, machine drafts, and arbitrary
URLs do not enter the public summary. The exact deck token intentionally remains
in the public localized text as the P12-11B inline-replacement anchor; no whole-
row link is implied. `reviewed: true` is required even when the final row count
is zero; a missing review is not an empty decision.

The curated feature panel contains every approved Landing feature item for its
selected week, categorized as `new_deck` or `new_technology`. `new_deck` items
sort before `new_technology` items; ordering within a category is maintained by
the reviewed source. Difference-card suggestions prioritize cards newly
present or increased against the same four-week construction reference. Those
suggestions do not choose the final four-card display; a reviewer selects four
cards from the exact featured deck. Main-deck construction deviation remains
the eligibility formula, while sideboard cards may be chosen editorially but
do not trigger `build_shift`.

The feature panel defaults to the current week and may load a prior admitted
Landing feature week from the feature-history index. This section-level selection changes
only the curated feature content. The Landing weekly brief, environment shares,
composition, and reviewed weekly summary continue to describe the
current Landing document. Feature history is therefore not a historical Landing
statistics contract.

Current and historical Feature titles and classification identifiers are derived
from the selected exact deck under the current classifier and shared name catalog.
The selected deck, editorial category, order, prose and display cards remain the
reviewed choices. A taxonomy migration does not select a replacement deck or
rewrite the Owner's historical prose.

### 24.7 Empty and refresh states

No admitted event is a valid `no_events` state and has an automatically empty
summary because there is no current editorial subject. Events with no approved
feature are a valid empty-feature state. For a ready week, an empty human-final
summary is valid only after explicit review. Missing comparison data is
unavailable, not zero.
Malformed, internally inconsistent, or missing required Landing data blocks
publication.

An additive late event may refresh unreviewed machine facts. If it changes the
facts behind reviewed editorial content, the last admitted Landing remains
public until explicit re-review; refreshed facts must not be combined with
stale approved copy. External card-image failure is non-blocking and must not
remove readable names, values, or navigation.

## 25. Classifier closure and statistical meaning

Classifier closure is a provenance and deterministic-restatement mechanism; it
does not change any formula in this specification. For the initial V1
migration, there is no new classifier decision, so retained-corpus comparison
must show unchanged classification identities and statistical payload after
provenance, Schema-version, and resulting exact-SHA fields are excluded. Any
other difference is an unexplained migration change and blocks materialization.

That migration check is not a permanent restriction on classifier maintenance.
After the Owner accepts a new canonical classifier subject, explicit closure may
materialize the deterministic classification and statistical consequences of
that accepted subject from retained inputs. It must still stop for a new
classifier, statistical, product, name, Unknown-treatment, or Landing editorial
decision. No historical source is refetched and no Owner-reviewed content is
silently rewritten to match new machine facts.
