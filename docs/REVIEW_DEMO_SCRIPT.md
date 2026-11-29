# First-review demonstration script (about 8-10 minutes)

**Before the review (do all of this the day before, with the real laptop):** run the full manual checklist; enroll two
consenting classmates in the room's lighting; run the demo once end to end; make a database backup; keep a screenshot
and a CSV from a successful run as a fallback. Close Zoom/Teams/Chrome tabs that use the camera.

1. **Introduce (1 min)** - problem (manual attendance), what the prototype does, that it is software only and runs locally. State
   the four concepts: person detection -> face detection -> recognition -> attendance.
2. **Dashboard (30 s)** - totals, model status ("ready").
3. **Student registration (1 min)** - add `ST001`; show the validation (duplicate ID rejected, name required); show **Not Enrolled**.
4. **Face enrollment (2 min)** - follow the prompts, show a rejected frame (cover the lens or show two faces), complete the 5 samples;
   status flips to **Enrolled**. Say: only numeric embeddings are stored, no photos.
5. **Live attendance (3 min)** - start a session, start monitoring. Show the person box, name + score, count. Wait for the
   attendance entry. Stay in view: no duplicate. Bring in an unregistered person: **Unknown**. Bring in the second enrolled
   person: second entry.
6. **Records (1 min)** - history by session/student, export CSV, open it. Mention manual correction with audit log.
7. **Privacy and limits (1 min)** - local processing, consent, errors possible, no liveness detection, CPU speed.
8. **Future work (30 s)** - Jetson/TensorRT, larger models, liveness, more cameras.

If something fails live: say so, show the fallback screenshot/CSV, and explain the cause rather than claiming it worked.
