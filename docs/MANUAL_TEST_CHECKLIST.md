# Manual test checklist (needs the Windows laptop, webcam and consenting people)

Tick only what you actually observed. Write the date and any problem next to each item.

## 0. Setup
- [ ] `python scripts\check_environment.py --camera` shows all packages `[ok]`, three model files `[ok]`, "face models load", and a camera index
- [ ] `python -m unittest discover -s tests -t .` -> `OK`
- [ ] `python main.py` opens the window; status bar finally says "All AI models ready."

## 1. The 13-step specification test
1. [ ] Application launches
2. [ ] Add student `ST001` + a test name (Student Management); it shows **Not Enrolled**
3. [ ] Enroll ST001 (5 samples, vary the pose); status becomes **Enrolled**
       - [ ] covering the lens / leaving the frame -> "No face detected"
       - [ ] two people in view -> "More than one face"
       - [ ] pressing Capture repeatedly without moving -> "Too similar..." / "wait a moment"
4. [ ] Add `ST002` and enroll a *different* person
       - [ ] trying to enroll person A under ST002 is refused ("already matches ST001")
5. [ ] Live Monitoring: enter a session name, **Start session**
6. [ ] **Start monitoring**; person 1 in front of camera
7. [ ] Person box appears; the correct name appears with a score; people count = 1
8. [ ] Attendance for ST001 is recorded **once** (list on the right, Attendance Records page)
9. [ ] Staying in view for a minute creates **no** second record
10. [ ] An unregistered person is labelled **Unknown** (never a registered name). Note the score shown
11. [ ] Person 2 comes into view -> ST002 recorded
12. [ ] Close and restart the app: students, enrolled status and attendance history are still there; (data survives)
13. [ ] Attendance Records > Export CSV; open it in Excel; contents match the table
- [ ] Stop monitoring / close the app while the camera is on: webcam light turns off, no process left in Task Manager

## 2. Extra checks
- [ ] Delete a student: confirmation appears, face data removed, old attendance rows remain
- [ ] Unplug the USB webcam during monitoring: a clear error appears, app stays open
- [ ] Rename `models\yolov8n.pt` and restart: Live Monitoring refuses to start with a clear message (rename it back afterwards)
- [ ] Manual add/remove of a record writes entries visible in *View audit log*
- [ ] Settings > Back up database creates a file in `data\backups`
- [ ] Record what FPS you see (Live Monitoring) and the typical scores for a true match and for a stranger; use them to set the threshold
