# Sound rules

Written and committed before the first real run of the agent existed, so no rule was chosen to make a bad run sound bad.
Input: the spans of one trace, read back from Sentry's API. Nothing else. The code is `web/score.js`.

1. **Clock.** Four seconds of the run are one second of music, for every run.
2. **Beat.** A tool call starts on the nearest eighth of a second of music. Tool calls asked for in the same model answer
   start together and are strummed, 0.04 s apart, in the order of the trace.
3. **The tune.** Every *new* tool call (same tool and same arguments never seen before in this run) plays the next note of
   the opening melody of Grieg's "Morning Mood" (1875, public domain): 24 notes, then from the top again.
4. **A repeat.** A tool call with the same tool and the same arguments as an earlier one plays *the note it had before*.
   So new work moves the tune on, and repeated work holds it back.
5. **Length.** A note lasts as long as its span, and rings for at least 0.4 s so that a call of 1 ms can be heard.
6. **Model calls.** One low held fifth under the tune for exactly as long as the model call takes. More input tokens = louder
   (each doubling adds one step).
7. **Errors.** A tool call with an error status sounds together with the note a half tone below it: a wrong note.
8. **Idle time.** No span = silence.
9. **The end.** If the agent span ended with status ok, the home chord closes the piece. If not, the music just stops.

What the music does not contain: whether the answer was right. The grade is on the span as `eval.correct`, and the score
code never reads it.
