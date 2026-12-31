# Race Ex4: autonomous track car

A small WiFi camera car that drives itself along a dashed line on hand-drawn
tracks, and a simulator of the car and the tracks.

**Status: finished.** On 29 December 2026 the real car drove three boards by itself, 5 to 6 full laps
in a minute on each.

| I want to | Go to |
|---|---|
| See the car drive | [The races](#the-races) |
| Try it without a car | [Quick start](#quick-start) |
| Read the results | [docs/framework-results.md](docs/framework-results.md) |
| Understand the program | [docs/architecture.md](docs/architecture.md) |
| Drive the real car | [docs/race-day.md](docs/race-day.md) |

## The races

The car drives alone: a computer reads its camera over WiFi and sends back wheel and speed. Each
picture shows about one lap, filmed from above on the left, and what the program sees on the right.
**Click a picture for the full minute.**

All three races used the same program and settings: **speed 20** on straights and in turns, **wheel from
42.1 to 60.8** (50 is straight, and these are the ends the wheels really reach), and no steering trim.
The laps were counted on the phone videos.

### Race 1: printed white board, 6 laps

[![Race 1](races/race1_printed_board/preview.gif)](races/race1_printed_board/phone.mp4)

Six full laps, and no wheel crossed a border.
[Phone video](races/race1_printed_board/phone.mp4) ·
[Original video](races/race1_printed_board/original.mp4) ·
[Overlay video](races/race1_printed_board/overlay.mp4) ·
[CSV](races/race1_printed_board/frames.csv)

### Race 2: long white board, 5 laps

[![Race 2](races/race2_long_white_board/preview.gif)](races/race2_long_white_board/phone.mp4)

Five full laps. The program itself estimated 4 (`summary.txt`), but the phone video decides. Two wheels
crossed the inner border twice, at 0:08 and 0:20, for about 0.4 seconds.
[Phone video](races/race2_long_white_board/phone.mp4) ·
[Original video](races/race2_long_white_board/original.mp4) ·
[Overlay video](races/race2_long_white_board/overlay.mp4) ·
[CSV](races/race2_long_white_board/frames.csv)

### Race 3: pink board 5, the difficult one, 5 laps

[![Race 3](races/race3_pink_board_5/preview.gif)](races/race3_pink_board_5/phone.mp4)

Five full laps. The program itself estimated 6, but the phone video decides.
[Phone video](races/race3_pink_board_5/phone.mp4) ·
[Original video](races/race3_pink_board_5/original.mp4) ·
[Overlay video](races/race3_pink_board_5/overlay.mp4) ·
[CSV](races/race3_pink_board_5/frames.csv)

- **It leaves the lane for moments and comes back.** In the top left turn it goes partly over the outer
  border, most visibly at about 0:09, 0:31 and 0:42. There are 11 crossings in the minute. In 10 of them
  at most two wheels are outside, for less than a second. At 0:48 a third wheel crosses for a moment.
  [All of them are listed](docs/framework-results.md#leaving-the-lane).
- **Expected improvements, not tested:**
  - The drive could be smoother, but that depends on the hardware, mainly on the turning radius of the
    car. It is about 16 cm to the left and 11.5 cm to the right at speed 20, which is large for the narrow
    turns of this board.
  - A lower speed could also make the drive smoother, at the cost of fewer laps in a minute.
  - Stronger hardware could also make it smoother.

Every file of the races is explained in [races/README.md](races/README.md).

## Quick start

You need Python 3.12 or later for the versions in `requirements.txt`. We used 3.15 on Windows 10. No car is
needed for these.

```powershell
python -m pip install -r requirements.txt
python src/main.py simulate --board 5      # the simulated car drives, any key stops it
python src/main.py video                   # a window with a button to upload your own video
python src/main.py ar                      # place virtual traffic lights and people on a live map
```

## The problem

The car has a camera on its roof and no computer of its own that can drive.
It sends video to a computer over WiFi, and the computer sends back steering
and speed. The software has to:

1. Find the dashed line and the two border lines in each video frame, on white
   and on pink boards, in changing light.
2. Steer along the dashed line without crossing a border line.
3. Complete as many clockwise laps as possible in one minute: fast on straights,
   slower before turns.
4. Act only on fresh frames, because a late command steers the car by an old
   picture.
5. Recover when the dashed line disappears, and stop when there is nothing to
   follow.
6. Save enough data from every run to find out what went wrong.

## Scope

### Included

- Line detection with classic computer vision, one algorithm for every track.
- A video overlay: lane center, yellow line, limit line, four dots, steering
  (0-100) and speed.
- Steering, recovery, speed control and lap counting.
- A simulator with six boards: four from the pictures in `Race Ex4.docx`, board 5 and a printed board.
- A window to upload a video and get it back with the overlay.
- A live map with virtual traffic lights, crosswalks and people, for the simulated car and for the
  real one. The car reacts to them only by what it sees in its picture.
- For each run: original video, overlay video, frame CSV and turns CSV, plus
  line visibility and a latency report.
- A fixed benchmark for the simulator and for real videos.
- A document that defines the training mechanism (automatic parameter tuning).
  The tuning itself is not built.
- The link to the real car, with a dry-run mode that sends nothing.
- Manual keyboard driving, as an option.

### Not included

- AI models, reinforcement learning or any other model training.
- Depth estimation, detection of real obstacles and mapping for finding the way home.
- Reverse in autonomous driving.
- Support for other car models, and changes to the car's hardware or firmware.

The requirements are in [SRS.docx](SRS.docx), the scope of the work in [SOW.docx](SOW.docx), and the testing
strategy in [docs/STP.md](docs/STP.md).

## The car and the tracks

- The car is an RCFPV, model 6401. The address, port and packet layout come from the
  reference repository
  [naomital/my-car-control](https://github.com/naomital/my-car-control). Driving forward
  and steering were tested on our car.
- Steering is 0 to 100: 50 is straight, 25 is 45 degrees left, 75 is 45 degrees
  right. This is the wanted direction. The wheels reach only about 14 degrees left
  (42.1 on the scale) and 19.5 degrees right (60.8). Beyond that the car gets the
  outermost byte of that side.
- There are six boards: white #1, pink 2, 4 and 5, and a printed white one, each 70 x 100 cm, and a
  long white board without a number, 60 x 160 cm. The lines are black,
  about 0.5 cm wide, with dashes of 1 to 7 cm.
- Measured: 95 cm/s at speed 100 (byte `0xFF`), about 33 cm/s at speed 20 (`0x99`) and only
  about 17 cm/s at speed 15.
  The turning radius, to the middle of the car, is 16 cm left and 11.5 cm right at speed 20,
  and grows with the speed. The lens is 3 cm high, tilted 2.5 degrees upward and 110
  degrees wide.
- `SPEED_LIMIT` in `src/config.py` is the highest speed the program sends by itself. Raise
  it only after a clean lap.

## Values that are not measured yet

These values are not exact. All but the last are marked TEMPORARY in `src/config.py`. A result that
depends on them says nothing certain about the real car.

| Value | Placeholder | Status |
|---|---|---|
| Distance from rear axle to lens | 3 cm | Assumed |
| Delay of the computer screen in latency-test | 0.03 s | Assumed. It moves time between the video delay and the command delay, and their sum stays the same. |
| Turning radius at speed 60 | 22.5 cm left, 17 cm right | Measured, but with the old steering ends. At speed 20 it changes the plan by about 0.5 cm. |
| Noise in the simulated picture | 3 gray levels | Chosen by eye |
| Lane width when only one border is visible | 12 cm | Assumed |
| Lane widths of boards #1 and 4 | Taken from the pictures | Not measured, about 10 to 14 cm |

The turning radius is measured from the center of the circle to the middle of the car.

## Run the simulator

```powershell
python src/main.py simulate --board 2      # or 1, 4, 5, printed, white
```

Any key in the window stops the run. Options:
`--seconds`, `--turn-speed` and `--straight-speed` (0 to 100), and `--no-window`. The
tests run with `python -m pytest -q`.

### Files of a run

Each run gets a folder in `output/`:

| File | Content |
|---|---|
| `original.mp4` | Every frame that arrived |
| `overlay.mp4` | The same frames with the lines, the dots, steering and speed |
| `frames.csv` | One row for each frame: `time`, `frame`, `wheel`, `speed`. A processed frame has the command that was sent because of it. A skipped frame has the command that was in force when it arrived. |
| `turns.csv` | One row for each turn: number, lap, direction, size in degrees, start and end in seconds and in driven cm, and whether the track memory held the speed down before it |
| `timing.csv` | When each stage finished with each processed frame, and whether it saw the dashed line |
| `summary.txt` | Line visibility, latency percentiles, dropped frames, turns and laps |
| `metadata.json` | The settings of the run: mode, board, speeds, delays, noise seed and versions. Runs from before the evening of 29 December 2026 do not have it, and so the three races do not either. |

Times are in seconds from the first frame. Times in the CSV files are exact, while the
videos play at a constant rate: the one that the camera reports. The camera of the car reports 30
frames per second and about 25 arrive, so these videos play 1.2 times too fast. If the computer is too slow
for the simulator, its videos get the mean rate that was really reached.

`simulate` follows the real clock, so two runs differ a little. With `--fixed-step` it uses a
simulated clock and shows no window, and equal runs save equal commands.

### How it steers

The car plans a short way ahead for every frame:

1. **Remember.** The dashes and border lines of the last 1.8 seconds are kept, because in
   a narrow turn the lines beside the car are already outside the picture. If the dashes
   end, the line goes on as an arc that stays between the remembered borders. A dash that
   lies on a remembered border or behind one is ignored.
2. **Try.** A drive of about 44 cm has 5 parts, and each part is full left, straight or
   full right. That gives 3⁵ = 243 drives. The car model tells where each one leads.
3. **Score.** A drive costs more if a wheel comes closer than 2.5 cm to a border, if it is
   far from the dashed line, if it ends in another direction than the line, and if the
   steering changes often. Getting farther along the line costs less.
4. **Act.** Only the first part of the cheapest drive is used. The next frame plans again.

The plan starts where the car will be when the command takes effect. For that the program
has to know how the car moves. The commands tell it at once, but not exactly, because the
real speed changes. So the camera corrects it, up to the time of the newest frame:

- **Turning:** when the car turns right, the room above the horizon moves left in the picture.
- **Speed:** the lines of a frame from about 0.12 s ago are moved back until they lie on the
  lines of the newest frame. If the lines do not show the distance, the estimate is kept.

The orange and blue
dots are shown on the video, but the steering does not come from the slope between them.

| State | When | What the car does |
|---|---|---|
| Follow | The dashed line is close | Plans along the dashed line |
| Finish turn | The line is lost in a turn | Plans with the lines it remembers, for up to 1 s, or 0.5 s without any line |
| Align | Only border lines are visible | Plans along the center between them |
| Stopped | Nothing to follow | Stops, and drives on when a line is visible again |
| Stopped | Outside the lane for 1.5 s | Stops, and drives on only when dashes between two borders are visible |

### Turns and laps

The turns, the track memory and one of the two lap counts come from this estimated
movement, because the car does not report its position. In the simulator the true
number of laps is printed next to it. On the real car, check the laps on the video.

## Virtual traffic: place objects while the car drives

```powershell
python src/main.py ar --board white        # or 1, 2, 4, 5, printed
```

![The map of the mode ar](docs/images/ar-map.png)

The map is on the left, and the picture that the car sees is on the right. The run has no time limit. The
stop button, any key, or closing the window ends it.

| Button | What it places |
|---|---|
| Green light / red light | A traffic light that starts with this color. Icons below choose the left, the right or both sides. |
| Crosswalk | An empty crosswalk |
| Pedestrians | Asks how many, together or one by one, and how many on each side. The arrows swap the sides. |
| Trash can with objects | Deletes everything |
| Stop | Ends the run and saves it |

- **Place:** move the mouse to the track. A ghost shows the place and the space that the object takes. Click
  to place it, or use the right mouse button to put it away.
- **Green ghost:** allowed. **Orange:** allowed, but the car may not be able to stop. An eye means that a bend
  hides the light until it is close. **Red:** refused.
- **Yellow triangle on the ghost of a green light:** the light may change too late here, and the car passes it on
  green. A green light changes only after the car has seen it. For that the car has to see it at least 42 cm before
  the stop line, or 51 cm with the real car. The place is too close to the car, or behind a bend. A light that starts
  red has no such problem.
- **Move:** drag an object. It starts again from its first state.
- **Change:** click an object for a small menu. A light can be broken in five ways or repaired. A crosswalk can
  stay, disappear after the car (the default), or disappear 5 seconds after the car saw it.
- **Orange part in front of the car:** a stop line there comes too late, about 11.5 cm. For a light, its line is
  15 cm before it.
- **Red parts:** closer than 40 cm to another light. They show only while a light is placed or dragged.
- **Yellow triangle on a placed object:** the car has passed the object, but it stays because it is broken.

What the car does:

| It sees | It |
|---|---|
| Red, yellow, or a light that is off | Stops at the line. If that is not possible any more, it drives on and logs `too late`. |
| Red and yellow together | Does not start yet, or stops |
| Green | Drives, if nobody is on or beside the crosswalk |
| A person on the crosswalk or waiting beside it | Always brakes |
| An empty crosswalk | Drives on |

If a light does not change for 10 seconds, the car reports a suspected fault and stays until the light is
repaired or deleted.

Besides the usual files, a run saves `ar.mp4`, which is what the car saw, and `events.csv` with everything that
happened to the objects. Its distance is from the front of the car to the stop line, and negative behind it.
`overlay.mp4` is made from the original pictures and shows no objects.

**Limits:**

- With the real car it was tested only on recordings and in the simulator, see below.
- In tests with a controlled clock, an object whose stop line appears 15 cm ahead was always obeyed. On a slow
  computer the reaction takes longer.
- In sharp turns the car cannot see where the lane goes. It then stops up to about 8 cm before the line or 2 cm
  behind it, and some lights are visible only when it is too late.

- In a turn the car stands at an angle, and one side of a crosswalk can be outside the picture. Then it waits up to
  about 3 seconds longer than needed, because somebody could still be there. At a few places in very sharp turns
  it sees almost nothing of the crosswalk and waits up to 13 seconds.

### With the real car

```powershell
python src/main.py drive --ar --board white                 # dry run, nothing is sent
python src/main.py drive --ar --board white --send          # really drives the car
python src/main.py drive --ar --board white --video races/race2_long_white_board/original.mp4
```

The real car does not report where it is, so the program finds out: it compares the lines in the picture with
the lines of the board. For that it needs a start. **First click on the map where the front of the car
stands**, as exactly as you can. The dashes on the map help. With `--send` the car drives off right after that
click.

- If the program is not sure where the car is, the car stops, and drives on by itself as soon as it is sure
  again. The window and `events.csv` say so (`place lost`, `place found`).
- After 2 seconds without a sure place it asks for a new click. Clicks in the first second after the question
  are ignored, so that a click for an object does not become the new start.
- With `--video` a still picture waits for your click. The car in a recording drives on whatever is commanded.
- The orange part of the map is longer here, about 17 cm, because finding the place takes time. This number is
  calculated and not measured with the real car.
- `--seconds` works as in `drive`, 60 by default, and begins when the place is known.

## Drive the real car

Read [docs/race-day.md](docs/race-day.md) first.

```powershell
python src/main.py latency-test      # how late the video is, motor off, needs the car
python src/main.py steering-test     # how far the wheels turn, motor off, dry run
python src/main.py manual            # keyboard, dry run
python src/main.py drive             # by itself, dry run
python src/main.py drive --send      # by itself, really drives the car
```

Without `--send` the packets are printed and nothing is sent. Both modes need the video
stream of the car. To try them without a car, add `--video videos/7.mp4`. Such a run can
never send.

| Key in manual mode | Action |
|---|---|
| A / D | Steer left / right |
| C | Center the steering |
| W / S | Drive forward / backward |
| + / - | Raise / lower the forward speed, also while driving. The picture shows the value and `MAXIMUM` at the end of the range. |
| Space | Stop, keep the steering |
| X | Stop and center the steering |
| P | Save a screenshot in `output/` |
| Q / Esc | Quit and stop the car |

In `drive`, any key in the video window stops the car.

## Video replay: find the lines in a video

```powershell
python src/main.py video                          # choose a video in a window
python src/main.py video videos/7.mp4 my.mp4      # or name one or more files
```

![The window of the video mode](docs/images/video-replay.png)

**Upload video...** asks for a file, and the bar shows the progress. After that, **Open overlay** plays the
result. The video has to be from the camera of the car, or at least 16:9. To try it at once, use
`races/race1_printed_board/original.mp4`.

Both ways save each video with the overlay, and a CSV with the steering and speed that the
program would command, in `output/` and prints in how many frames a
line was found. Video 12 shows a different track, with white dashes on a dark road.
Lines found there are not reliable.

| Color | Meaning |
|---|---|
| Yellow line | The dashed line |
| Green dot | The point of the yellow line closest to the car. The front of the car is below the picture, so the dot is at the lowest visible point. |
| Orange and blue dots | Near and far end of the next dash |
| Pink line | The limit up to which dashes are used for steering, 25 cm from the rear axle |
| Red dot | The farthest visible point of the track, only beyond the limit |
| Light blue line | Center of the lane |
| Small dark red dots | Points found on the border lines |

## Benchmark

```powershell
python src/main.py benchmark
```

This drives 60 simulated seconds on every board, runs detection on every video in
`videos/`, and saves `benchmark.csv`. It takes several minutes. Two runs of the same
version give the same laps and detections. Only the processing times change. The full
latency, with the video link, is in the `summary.txt` of a run.

## Tests

```powershell
python -m pytest -q                 # about 10 minutes on an old laptop
python -m pytest -q -m slow         # the long runs
```

No test can reach the real car. The strategy is in [docs/STP.md](docs/STP.md), and the last results are in
[docs/test-report.md](docs/test-report.md).

## Documents

| Document | Content |
|---|---|
| [SRS.docx](SRS.docx) | Software requirements, each with its acceptance criterion and status |
| [SOW.docx](SOW.docx) | Scope of the work |
| [docs/simulation-review.md](docs/simulation-review.md) | Review of related simulations, and why we built our own |
| [docs/architecture.md](docs/architecture.md) | The parts, the way from a frame to a command, diagrams |
| [docs/training-mechanism.md](docs/training-mechanism.md) | Training mechanism and benchmark, in the simulator and on real videos |
| [docs/STP.md](docs/STP.md), [docs/STD.md](docs/STD.md) | Testing strategy and test cases |
| [docs/test-report.md](docs/test-report.md) | Test results, coverage, and bugs that were added on purpose |
| [docs/race-day.md](docs/race-day.md) | Checklist for driving the real car |
| [docs/measured-car.md](docs/measured-car.md) | What was measured on the car, and how |
| [docs/framework-results.md](docs/framework-results.md) | Results of the races and the conclusion |
| [docs/acceptance.md](docs/acceptance.md) | Status of every assignment item and requirement |
| [docs/plan.md](docs/plan.md) | The plan from the beginning of the project |

## Folders

| Path | Content |
|---|---|
| `src/` | Source code. Board geometry is in `src/tracks/`. |
| `tests/` | Automated tests |
| `races/` | The three recorded races |
| `docs/` | Documents |
| `output/` | Files saved by runs. Not in the repository. |
| `videos/`, `my-car-control/` | Test videos and the reference repository. Not in the repository. |
