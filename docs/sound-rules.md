# Sound rules

Written and committed before the first real run of the agent existed, so no rule was chosen to make a bad run sound bad.
Input: the spans of one trace, read back from Sentry's API. Nothing else. The code is `web/score.js`.

1. **Clock.** Four seconds of the run are one second of music, for every run, plus the waiting time of rule 2.
2. **Beat.** Every tool call gets at least one beat of 0.25 s, because most of ours take under a millisecond and could not
   be heard. The clock waits for it. Tool calls asked for in the same model answer therefore play one after another, in the
   order of the trace.
3. **The tune.** Every *new* tool call (same tool and same arguments never seen before in this run) plays the next note of
   the opening melody of Grieg's "Morning Mood" (1875, public domain): 24 notes, then from the top again.
4. **A repeat.** A tool call with the same tool and the same arguments as an earlier one plays *the note it had before*.
   So new work moves the tune on, and repeated work holds it back.
5. **Length.** A note lasts as long as its span, but at least the one beat, and then fades.
6. **Model calls.** One low held fifth under the tune for exactly as long as the model call takes. More input tokens = louder
   (each doubling adds one step).
7. **Errors.** A tool call with an error status sounds together with the note a half tone below it: a wrong note.
8. **Idle time.** No span = silence.
9. **The end.** If the agent span ended with status ok, the home chord closes the piece. If not, the music just stops.

What the music does not contain: whether the answer was right. The grade is on the span as `eval.correct`, and the score
code never reads it.

## Changes

- 22 Dec 2026, 16:27 Sofia: first version, before any run.
- 22 Dec 2026, 16:31 Sofia: rule 2 changed after one smoke run on another model (a correct one, looked at, not listened to).
  It showed nine tool calls in one model answer, which the first version (all on the same beat, 0.04 s apart) would have
  blurred into one sound. Still before the first run of the tested agent.
- 22 Dec 2026, 17:06 Sofia: beat 0.25 s instead of 0.2 s, closer to the tempo of the melody. Still before the first run of the tested agent. A second smoke run on the other model had
  happened at 16:36; the change does not come from it.
