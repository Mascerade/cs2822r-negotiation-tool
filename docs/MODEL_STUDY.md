# Model study: which models to run

November 2026. Can cheaper models run NegotiAItor without losing quality?

## Setup

Two real cases from class were each rerun end to end (8 simulations, 6 rounds) under five setups: A (28 documents) and B (16 documents). `backend/scripts/run_case.py` reruns a case's documents with the models set in the environment.

Each run was graded by a reviewer agent that read every transcript, using the same rubric throughout:
- **Simulations:** each item scored 1 to 5:
  - stays in character
  - grounded in its own side's documents
  - information walls hold
  - realistic pushback
  - the counterpart fits its assigned profile
  - formal moves match what was said
- **Lessons:** overall 1 to 5, compared with the original run.

The original runs were graded the same way as the reference. One setup reran the original models, to measure how much results vary from run to run.

| Setup | Simulations | Everything else |
|---|---|---|
| Original | Haiku 4.5 (fixed thinking budget) | Sonnet 5.5, effort high / medium |
| A. Rerun of original | same | same |
| B | Haiku 5.5, effort low | Sonnet 5.5, effort high / medium |
| C | Haiku 5.5, effort medium | Sonnet 5.5, effort high / medium |
| **E (new default)** | **Haiku 5.5, effort low** | **Sonnet 5.5, effort medium / low** |
| D | Haiku 5.5, effort low | Haiku 5.5 |

## Results (per case: A / B)

| Setup | Cost | Explore time | Sim rubric avg | Invalid moves | Lessons |
|---|---|---|---|---|---|
| Original | $2.60* / $1.57 | about 5-8 min | 4.3 / 4.3 | 6 / 3 | 4 / 4 |
| A. Rerun | $2.03 / $1.64 | 7-8 min | 4.4 / 4.7 | 13 / 10 | 4 / 4 |
| B | $0.84 / $0.68 | 4-5 min | 4.8 / 4.7 | 1 / 1 | 4 / 4 |
| C | $0.86 / $0.65 | 5 min | 4.8 / 4.8 | 0 / 0 | 4 / 4 |
| **E** | **$0.57 / $0.48** | **3.5-4 min** | **4.9 / 4.8** | **0 / 1** | **4 / 4** |
| D | $0.20 / $0.16 | about 8 min total | 4.6 / 4.8 | 0 / 0 | 3 / 3 |

\* Single-pass estimate; the recorded $3.05 includes a second synthesis after a timeout.

All setups verified every quote they cited, and every run kept the user on the right side.

## What we learned

1. **Haiku 5.5 simulates as well as Haiku 4.5, at a tenth of the price.** Simulations used to be about two thirds of the bill. On Haiku 5.5 they cost $0.10 to $0.18 per case, and Sonnet is about 80% of what's left.
2. **Haiku 5.5 fixes a real bug in our simulations.** With Haiku 4.5, sides often agreed out loud and then "accepted" a deal nobody had formally proposed, which the engine rejects. That happened in 8 of 16 reruns, so many "no deal" endings were really unrecorded agreements. Haiku 5.5 almost never does this (1 invalid move or fewer per case).
3. **Sonnet can think one level less.** Effort medium/low instead of high/medium cut its cost by about 30% with no visible change in lessons, quiz or map.
4. **Sonnet still has to do the reading.** With Haiku 5.5 as the analyst, the analysis dropped pivotal facts. In case B it missed a leaked order, "do not give anything in writing", and the top lesson flipped to "get it in writing", the opposite of the right advice. It also needed a 64K output limit, because its analysis and synthesis ran past 24K tokens.
5. **Run-to-run noise is large.** Rerunning the same setup repeated only 55-65% of lessons as the same idea, though the top 4-5 lessons per case were stable. Deal counts moved by 2 of 8. Differences smaller than that are not evidence.
6. **New failure mode: Haiku 5.5 closes deals more readily.** In case A it reached deals in 8 of 8 simulations under setups C and E, versus 3 to 5 of 8 with Haiku 4.5. The user's own agent sometimes gave up a red line, for example accepting that whereabouts are known only for people who register. The counterparts still resisted well. A prompt fix to hold red lines is the next step.

## Decision

The new default on the Anthropic provider is setup E: Haiku 5.5 simulations at low effort, plus Sonnet 5.5 at medium effort for analysis and synthesis and low for everything else. It costs about $0.50 to $0.60 per case instead of about $2.00 to $2.60, and exploring takes about 4 minutes instead of 8, with lessons at the same quality. The Harvard gateway keeps Haiku 4.5 until Haiku 5.5 is confirmed there.

## What this does not show

- Two cases, one run per setup per case. Given the noise above, small differences between B, C and E are not meaningful.
- The graders are AI reviewers reading transcripts, not negotiation experts, and not the people who will sit at the table.
- The simulations are scored for realism, not for whether they predict the real negotiation. That needs the class simulations as ground truth.
