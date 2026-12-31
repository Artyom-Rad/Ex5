# Software Test Plan (STP)

The testing strategy of Race Ex4. The test cases are in [STD.md](STD.md), and the results are in
[test-report.md](test-report.md).

**In short:** every part is tested alone with a controlled clock, then all parts together in the
simulator, then the program with recorded videos, and last the real car on the track. Faults are added
on purpose at every step: lost lines, old frames, lost packets, a slow computer, broken files. The tests
are tested too: we put bugs into the program and check that a test finds them.

## 1. Scope and objectives

| Tested | Where |
|---|---|
| Simulated car: movement, limits, start, shutdown | `src/simulator.py`, `src/car_model.py`, `src/commands.py` |
| Boards: size, lane, borders, leaving the lane | `src/track.py`, `src/tracks/` |
| Commands: `wheel` and `speed`, wrong values, floods | `src/commands.py`, `Simulator.send` |
| Delays, jitter, lost and old commands, video delay | `src/simulator.py`, `src/pipeline.py` |
| Files of a run: videos, CSV tables, summary | `src/recorder.py`, `src/reports.py`, `src/main.py` |
| Speed and memory on a computer without a graphics card | the whole program |
| Line detection, on simulated pictures and on frames of real videos | `src/detection.py`, `src/camera_model.py` |
| Steering, state, speed, remembered lines, measured motion | `src/planner.py`, `src/controller.py`, `src/local_map.py`, `src/camera_motion.py`, `src/laps.py` |
| Packets, stop, threads, video stream, with a fake car | `src/car_link.py`, `src/pipeline.py`, `src/sources.py`, `src/shutdown.py` |
| Manual driving and the measuring tools, with a fake car | `src/manual.py`, `src/steering_test.py`, `src/latency_test.py` |
| Finding the real car on the board | `src/localizer.py`, `src/ar_drive.py` |
| Virtual objects: world, drawing, detection, rules, map window | `src/virtual_world.py`, `src/ar_view.py`, `src/object_detection.py`, `src/traffic_rules.py`, `src/ar_drive.py`, `src/ar_window.py`, `src/ar_icons.py` |
| Video replay and its upload window | `src/replay_window.py`, `src/video_files.py`, `src/main.py` |

**Objectives:** find out whether the simulated car drives a full lap in under a minute inside the
lane, whether the simulator can be trusted and repeated, and whether the saved files tell the truth.

**Not tested automatically:** the real car, its WiFi link and its video stream. No test may send
anything to the car. `tests/conftest.py` blocks every address except the own computer. The real car is
tested on the track by the checklist in [race-day.md](race-day.md), see section 9.

### Facts that the tests use

| Item | Value | Source |
|---|---|---|
| Units | cm, seconds, radians for headings. x runs along the long side, y points down. | `track.py`, `car_model.py` |
| Boards | 1, 2, 4, 5 and printed: 100 x 70 cm. White: 160 x 60 cm. | `config.py`, `tracks/` |
| Lap length | Board 1: 319 cm, 2: 312 cm, 4: 309 cm, 5: 312 cm, printed: 271 cm, white: 326 cm | measured by test |
| Lane width, between line middles | Board 1: 10.6 to 14.8, 2: 11.5 to 16.7, 4: 11.5 to 16.6, white: 11.0 to 22.4 cm | measured by test |
| Lines | 0.5 cm wide. The lane is left at the middle of the line. | `config.py`, `Track.contains` |
| Car | 6.8 x 3.0 cm, 4 cm between the axles, 3.2 cm over the rear wheels | `config.py` |
| `wheel` | 0 to 100, 50 is straight, one unit is 1.8 degrees. 55 is 9 degrees right. The wheels stop at 42.1 (14.1 degrees left) and 60.8 (19.5 degrees right). | `commands.py` |
| `speed` | 0 to 100, forward only. 20 is 33 cm/s, 100 is 95 cm/s, not linear. | `REAL_SPEEDS` |
| Turning radius at low speed | 16 cm left, 11.5 cm right, to the middle of the car | `config.py` |
| Physics step | At most 10 ms. The last step before each frame is shorter. | `Simulator.advance_to` |
| Frames | 30 per second, 640 x 360 | `config.py` |
| Delays | Video 125 ms, command 35 ms, both constant | `config.py` |
| Oldest usable frame | 0.3 s. After that the program sends stops. | `FRESHNESS_WINDOW` |
| Command repeat | 20 per second | `config.py` |
| Clock | `simulate` uses the real clock. Tests and `benchmark` use a controlled one. | `Simulator.__init__` |
| Files | `original.mp4`, `overlay.mp4`, `frames.csv` (`time, frame, wheel, speed`), `timing.csv`, `turns.csv`, `summary.txt`, `metadata.json` | `main.py` |

The test request names `camera.mp4`. The assignment gives no name, so the program keeps
`original.mp4`.

**The rule for the lane** is FR-008 of the SRS: at most two wheels cross a border at the same time, for
up to about one second, and the car comes back by itself. TC-RACE-001 checks it on all six boards.
There is one known limit: in the left half turn of board 1 a third wheel crosses for about 0.2 seconds in
the simulator. In a drive of a full minute all four were outside for a moment in one of the six laps. The dashed line bends there with a radius of about 13 cm, and the car needs 16. That is the
main reason. A rough calculation shows that the lane itself is wide enough, so another way into the turn
might avoid it. Some tests that add a fault, such as covered dashes in a turn, ask only that the car is never
outside with all four wheels.

## 2. Test strategy and levels

| Level | Aim | Marker |
|---|---|---|
| Unit | One function or class with a controlled clock | `unit` |
| Sanity | The simulator starts, drives, stops and closes | `unit` |
| Integration | Camera, detection, control, simulator and files together | `integration` |
| Stress and overflow | Floods, wrong payloads, several senders | `stress` |
| Performance and hardware limits | Frame rate, real-time factor, CPU, memory, busy computer | `hardware` |
| Long runs | Soak test and driving with faults | `slow`, left out by default |

- **Controlled clock first.** Only tests about real time, threads or saved runs use the real clock.
- **Faults are added in the link** between program and simulated car. The program does not know
  about them, as with a real fault. Changing `COMMAND_DELAY` would also tell the controller.
- **Failures stay visible.** No failing test is marked as expected.
- **No window opens.**

## 3. Test environment

| Item | Target | Used for the first report |
|---|---|---|
| Computer | Windows PC, CPU only, Intel Iris Xe class graphics | Linux cloud machine, 4 cores of an Intel Xeon at 2.1 GHz, no graphics card |
| Python | 3.12 or later, as the README asks | 3.13 |
| Packages | The versions in `requirements.txt` | OpenCV 5.1.0, NumPy 2.6.0 |

**Speed results from the cloud do not stand for the target computer.** The tests were therefore run again
on the Windows PC, see the end of the report.

```powershell
python -m pip install -r requirements.txt
python -m pytest                     # everything except the slow tests
python -m pytest -m slow             # the slow tests
python -m pytest -m hardware         # speed and memory
python -m coverage run --branch --source=src -m pytest
python -m coverage report -m         # the lines that never ran
```

## 4. Entry and exit criteria

**Entry**

- All tests are collected without an error.
- The board files load, and `python src/main.py simulate --no-window --seconds 2` ends by itself.
- For hardware tests: no other heavy program runs, and the computer is plugged in.

**Exit**

- Every test case in the STD was run, or its skip has a reason.
- No open defect of severity 1 or 2.
- Every failed test case has a defect with a number in the report.
- The hardware tests passed on the target computer.

## 5. Pass and fail rules

- **Pass:** every parameter of the test case meets the expected result.
- **Fail:** at least one parameter does not. The test case then counts as failed as a whole.
- **Skip:** a tool or file is missing. A skip is never a pass.
- A test that changes its result without a change in the code is a defect, in the test or in the
  program. It is not repeated until it passes.

## 6. Defect severity

| Severity | Meaning | Example |
|---|---|---|
| 1 Critical | The car can drive without control, or all data of a run is lost | A stop is ignored |
| 2 High | A requirement is not met, or part of the data is lost | The car leaves the lane |
| 3 Medium | Wrong in some conditions, with a way around it | Video too fast on a slow computer |
| 4 Low | Name, text or comfort | Another file name |

## 7. Risks

| Risk | Likelihood | Impact | Answer |
|---|---|---|---|
| The simulator differs from the real car: no slipping, no stall at low speed | High | High | Results count for the simulator only. Compare with recordings of the car. |
| The car leaves the lane in tight turns | High | High | TC-RACE-001, TC-GEO-005, and the crossings counted on the phone videos |
| The target computer is slower than the test computer | Medium | High | TC-HW-001 to 008 on the target, TC-LOG-007 |
| Another OpenCV version changes detection and driving | High | Medium | Fix the versions, run the tests after each update |
| Delay on the WiFi is longer or varies more than measured | Medium | High | TC-LAT-001 to 007, TC-SAFE-001 |
| A real-clock test fails because the computer is busy | Medium | Low | Wide limits, controlled clock where possible |
| A test reaches the real car | Low | High | `tests/conftest.py` blocks it |

## 8. Traceability

| Requirement | SRS | Test cases |
|---|---|---|
| A full lap in under 1 minute | FR-007, FR-017 | TC-UNIT-013, TC-RACE-001 |
| Without leaving the lane | FR-008 | TC-RACE-001, TC-GEO-003 to 010, TC-OFF-010, TC-LAT-007 |
| Simulated car and boards as measured | FR-036, FR-037 | TC-UNIT-005 to 007, TC-UNIT-011, TC-UNIT-012, TC-GEO-001 to 005, TC-OFF-004 to 008 |
| Steering scale of 0 to 100, different left and right | FR-012 | TC-UNIT-007 to 010, TC-OFF-001 to 003, TC-OFF-007 to 009 |
| Real-time control | FR-027 to FR-030, NFR-001 | TC-LAT-001 to 006, TC-STR-001 to 003, TC-STR-006 to 008, TC-HW-001 to 008 |
| Repeated command, lost packets | FR-003 | TC-LAT-005 |
| Safe stop, no control from old frames | FR-004, FR-029 | TC-LAT-002, TC-LAT-004, TC-SAFE-001 to 004, TC-UNIT-004 |
| Only valid commands | FR-012 | TC-UNIT-008 to 010, TC-STR-004, TC-STR-005 |
| Video of each run | FR-035 | TC-LOG-001, TC-LOG-002, TC-LOG-006, TC-LOG-007, TC-LOG-011, TC-LOG-013 |
| CSV with time, frame, wheel, speed | FR-039 | TC-LOG-002 to 009 |
| Metadata and summary | FR-032, FR-033, test request | TC-LOG-010, TC-LOG-012 |
| Repeatable results | FR-040 | TC-UNIT-001 to 003, TC-REP-001 to 003 |
| Documents match the tests | Test request | TC-DOC-001 |
| Overlay on a given video, uploaded by the user | FR-038, assignment line 7 | TC-VID-001 to TC-VID-006 |

The virtual objects are not in the SRS yet. Their requirements come from the task of the user:

| Requirement | Test cases |
|---|---|
| The car reacts only to what it sees in the picture | TC-AR-013, TC-AR-021 |
| Rules for placing and dragging | TC-AR-001, TC-AR-002, TC-AR-023, TC-MAP-004 to 008 |
| Colors, times, faults and disappearing of a light | TC-AR-003 to 006, TC-AR-019, TC-SEE-004 |
| Crosswalks and people in all 14 cases | TC-AR-008, TC-AR-010, TC-AR-017, TC-AR-024, TC-MAP-003 |
| The car stops before the line, from 15 cm on | TC-AR-009, TC-AR-014 to 016 |
| Deleting at any moment | TC-AR-007, TC-AR-018, TC-MAP-010, TC-MAP-011 |
| A wait does not lose the lane | TC-AR-020 |
| No false alarms, also in the pictures of the real car | TC-SEE-008, TC-SEE-011, TC-SEE-012 |
| Map window without text on its buttons | TC-MAP-001 to 012 |
| Files of a run | TC-AR-022 |
| The place of the real car is right, also in the recorded races | TC-LOC-001, TC-LOC-005 |
| The car stops if its place is not sure | TC-LOC-002, TC-LOC-003, TC-LOC-006, TC-LOC-008 |
| `drive --ar` is a dry run without `--send` | TC-LOC-007 |

Requirements that have their own test files, outside the numbered test cases:

| Requirement | SRS | Tests |
|---|---|---|
| Packets, repeated command, safe stop | FR-002 to FR-004 | `test_car_link.py`, `test_pipeline.py`, `test_main.py` |
| Manual driving and screenshot | FR-005, FR-006 | `test_manual.py` |
| Lines, dash sizes, dots, light | FR-009 to FR-011, FR-021 to FR-025, NFR-008 | `test_detection.py`, `test_overlay.py` |
| Steering by the planned path | FR-013, FR-014 | `test_planner.py`, `test_driving.py` |
| Lost line, finishing a turn, recovery | FR-015, FR-016 | `test_lost_lane.py`, `test_driving.py`, `test_controller.py` |
| Laps, speed, track memory | FR-017 to FR-020 | `test_laps.py`, `test_driving.py` |
| Benchmark | FR-040 | `test_benchmark.py` |

## 9. Extreme situations and edge cases

| Situation | What must happen | Tested in |
|---|---|---|
| No line at all, on a straight | Stop at once, drive on when a line is back | `test_driving.py` |
| Picture lost in a turn, short or long | Finish the turn for up to 0.5 s, then stop | `test_driving.py`, `test_controller.py` |
| Dashes missing on a straight, in a turn, for half a lap | Drive on by the borders | `test_driving.py` |
| False dashes: scribbles, broken borders, edge of the board | They are ignored | `test_lost_lane.py`, `test_detection.py` |
| Car outside the lane | Try to come back for 1.5 s, then stop | `test_lost_lane.py` |
| Darker, brighter or warmer light, tilted camera | Lines are still found | `test_detection.py` |
| Blank, black or missing picture | No line, no crash | `test_detection.py`, `test_camera_motion.py` |
| Old frames, a burst of old frames, a stream that ends | Never drive by them, stop | `test_pipeline.py`, `test_sources.py`, TC-LAT-002, TC-SAFE-001 |
| Delay, jitter, lost and swapped packets | TC-LAT-001 to 007 | `test_delays.py` |
| The network disappears, also during the stop | Keep trying for 10 s, then warn | `test_car_link.py`, `test_manual.py` |
| Wheel or speed outside the scale, NaN, infinity, text | Limited or refused | `test_commands.py`, TC-UNIT-008 to 010, TC-STR-004 |
| 5000 commands in a second, 100,000 waiting | Nothing is lost, the last one wins | `test_stress_overflow.py` |
| Slow or busy computer, a slow disk | Skip frames, never queue them for driving | `test_hardware_limits.py`, `test_recorder.py` |
| Ctrl+C, again during the stop, or a closed window | The car stops and the run is saved | `test_main.py`, `test_shutdown.py` |
| A table or a video cannot be written | The other files are still saved | `test_main.py` |
| A light or a person appears right in front of the car | Stop if possible, always brake for people, never crash | TC-AR-014 |
| An object is deleted while the car brakes or waits | Drive on | TC-AR-018 |
| The car is lifted, or put somewhere else | Stop, ask for its place, forget the old lines | TC-LOC-003, TC-LOC-006, TC-LOC-008 |
| A light never changes | Report it after 10 s and stay | TC-AR-012, TC-AR-019 |
| An uploaded file is missing, empty, no video, or not 16:9 | A clear message and no empty folder | TC-VID-002, TC-VID-003 |
| File names with spaces or Hebrew letters | Work as usual | TC-VID-001 |

## 10. On the real track

1. Dry run without sending, with the car moved by hand: do the lines and the steering look right?
2. First drive on the widest board, at speed 20, with a person ready to lift the car.
3. A race of 60 seconds on each board, filmed from above.
4. The phone video is checked for full laps, and for every wheel that crosses a border.
5. A fault is examined with `overlay.mp4`, `frames.csv` and `timing.csv` of the run, and becomes a test in
   the simulator where that is possible.

The races of 29 December 2026 are the result of this, see
[framework-results.md](framework-results.md).

## 11. Bugs on purpose

A test is worth something only if it fails when the program is wrong. So realistic bugs are put into a
copy of the program, one at a time: left and right swapped, a wrong sign, a missing limit, an old frame
used again. For each one a test has to fail. If none does, a test is added. The table is in
[test-report.md](test-report.md).
