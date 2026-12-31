# Architecture

How the program is built, and how a camera frame becomes a wheel and a speed command.
The commands to run it are in the [README](../README.md).

## 1. The parts

One control loop drives both the simulated and the real car. Only the two ends change: where
frames come from, and where commands go.

```mermaid
flowchart LR
    subgraph ends_in [Where frames come from]
        SIM[simulator.py<br>simulated camera]
        CAM[sources.py<br>CarCamera, WiFi video]
        VID[sources.py, video_files.py<br>video file]
    end
    subgraph core [The same for every mode]
        DET[detection.py<br>finds the lines]
        CTL[controller.py<br>state and speed]
        PLN[planner.py<br>steering]
        DET --> CTL
        CTL <--> PLN
    end
    subgraph ends_out [Where commands go]
        SIMCAR[simulator.py<br>simulated car]
        LINK[car_link.py<br>packets to the car]
        FILE[overlay video and CSV]
    end
    SIM --> DET
    CAM --> DET
    VID --> DET
    CTL --> SIMCAR
    CTL --> LINK
    CTL --> FILE
```

| Module in `src/` | What it does |
|---|---|
| `main.py` | Command line. Connects the parts of each mode and saves the runs. |
| `config.py` | Every setting, with its unit and where the number comes from |
| **Seeing** | |
| `sources.py` | Frames from the car camera, or from a video at its own speed |
| `camera_model.py` | Converts between pixels and points on the ground, with the lens distortion |
| `detection.py` | Finds the dashes, the borders, the lane center and the four dots |
| `camera_motion.py` | Measures from the pictures how far the car turned and drove |
| **Deciding** | |
| `car_model.py` | How the car moves. Estimates where it is now and will be soon. |
| `local_map.py` | Remembers the lines of the last 1.8 seconds, and removes false dashes |
| `planner.py` | Compares 243 short drives and chooses the steering |
| `controller.py` | Combines all this. Decides the state, the speed and when to stop. |
| `laps.py` | Turns, laps, and the track memory after the first lap |
| **Acting** | |
| `commands.py` | The command: wheel 0 to 100 and speed 0 to 100, always inside the limits |
| `car_link.py` | Turns a command into a packet and sends it, or only prints it |
| `pipeline.py`, `frames.py` | The three threads, and the slot that keeps only the newest frame |
| `shutdown.py` | Ctrl+C asks for a stop and never interrupts one |
| **Simulator** | |
| `track.py`, `tracks/` | The six boards in cm |
| `simulator.py` | Draws what the camera would see, moves the car, counts true laps and lane exits |
| **Results** | |
| `overlay.py` | Draws the lines, the dots, wheel and speed on a frame |
| `recorder.py`, `reports.py`, `video_files.py` | Videos, CSV files and the summary |
| `benchmark.py` | Measures all boards and videos in a way that can be repeated |
| **Virtual objects, mode `ar`** | |
| `virtual_world.py` | The lights, crosswalks and people: where they may stand, their timers, when they disappear |
| `ar_view.py` | Draws them into the camera picture, where the camera would see them |
| `object_detection.py` | Finds them again in the picture, by color, size and place |
| `traffic_rules.py` | Remembers what was seen and decides: stop or go |
| `localizer.py` | Finds the real car on the board, by the lines that it sees |
| `ar_drive.py` | Connects these parts with the pipeline and with the simulated or the real car |
| `ar_window.py`, `ar_icons.py` | The map with its buttons |
| **Tools** | |
| `replay_window.py` | The window with the upload button |
| `manual.py`, `steering_test.py`, `latency_test.py` | Driving by hand, and measuring the car |

## 2. From a frame to a command

```mermaid
flowchart TD
    F[Camera frame] --> G[View of the ground from above, in cm<br>camera_model.py]
    G --> P[Pixels darker than the board around them<br>are line pixels]
    P --> S[Short pieces are dashes, long ones are borders]
    S --> L[Dashes are joined to the yellow line,<br>the lane center lies between the borders<br>detection.py]
    F --> R[Room above the horizon, and moved lines]
    R --> M[How far the car turned and drove<br>camera_motion.py]
    M --> E[Where the car is, and where it will be<br>when the command takes effect<br>car_model.py]
    L --> Q[Lines of the last 1.8 s without false dashes<br>local_map.py]
    E --> Q
    Q --> D[243 short drives are compared<br>planner.py]
    E --> D
    D --> W[Wheel, 0 to 100]
    L --> C[State and speed<br>controller.py]
    C --> V[Speed, 0 to 100]
    W --> B[Bytes 9 and 10 of a 16-byte packet<br>car_link.py]
    V --> B
```

**Example.** The best drive begins with full right, which is 19.5 degrees. One unit of the wheel
is 1.8 degrees, so the wheel is 50 + 19.5 / 1.8 = 60.8. The packet gets the byte `0xC8`. Speed 20
becomes `0x99`.

**Why the car model is needed.** A frame is about 0.125 s old when it arrives, and the wheels react
0.035 s after a command. At 33 cm/s the car drives about 5 cm in that time. So the plan starts where
the car will be, not where the frame was taken.

## 3. Threads of a live run

```mermaid
flowchart LR
    SRC[Source] --> CAP([capture])
    CAP -->|newest frame| VIS([vision])
    VIS -->|newest detection| CON([control])
    CON -->|new command at once,<br>and 20 repeats per second| CAR[Car]
    CAP -->|every frame| REC([recorder])
    REC --> MP4[original.mp4]
```

- The slots between the stages hold one item. If vision is slow, frames are skipped and never queue.
- Control checks the age of the frame. If it is older than 0.3 s, the car gets a stop.
- If a stage ends or fails, all stages end, and control sends 10 stop packets.
- The recorder has a normal queue, because the video must not lose a frame.

## 4. States of the controller

```mermaid
stateDiagram-v2
    [*] --> STOPPED
    STOPPED --> FOLLOW: dashed line visible
    STOPPED --> ALIGN: only borders visible
    FOLLOW --> FINISH_TURN: line lost in a turn
    FOLLOW --> ALIGN: line lost on a straight
    FINISH_TURN --> FOLLOW: line found
    FINISH_TURN --> ALIGN: after 1 s, borders visible
    ALIGN --> FOLLOW: line within reach
    ALIGN --> FINISH_TURN: no line at all, in a turn
    FOLLOW --> STOPPED: no line on a straight,<br>or outside the lane for 1.5 s
    FINISH_TURN --> STOPPED: no line for 0.5 s,<br>or outside the lane for 1.5 s
    ALIGN --> STOPPED: no line on a straight,<br>or outside the lane for 1.5 s
    FOLLOW --> WAIT: red light or people ahead
    WAIT --> FOLLOW: free again
```

The rules are in `Controller._next_state`. The first rule that fits decides.

`WAIT` exists only with virtual objects. The car can enter it from every state but `STOPPED`, and goes back to the
state that fits the lane. While it stands there, the memory of the lines and all timers of the lane stand still,
because every wait is longer than the 1.8 s for which lines are remembered.

## 5. What the modes share

| Mode | Frames | Seeing and deciding | Commands go to | Clock |
|---|---|---|---|---|
| `simulate` | Simulator | The same | Simulated car | Real, or simulated with `--fixed-step` |
| `ar` | Simulator, and virtual objects drawn into the picture | The same, and the objects | Simulated car | Real |
| `drive --ar` | Car camera, or a file with `--video`, and virtual objects drawn into the picture | The same, and the objects | Real car, only with `--send` | Real |
| `drive --send` | Car camera | The same | Real car | Real |
| `drive` | Car camera, or a file with `--video` | The same. With a file, without memory of old lines. | Printed only | Real |
| `video` | Video file, every frame | The same, without memory of old lines | Overlay and CSV | Time in the video |
| `benchmark` | Simulator and video files | The same | Simulated car, or nothing | Simulated |
| `manual` | Car camera, or a file with `--video` | None, a person drives | Real car, only with `--send` | Real |

With a recorded file no old lines are kept, because the car in a recording does not follow our commands. The
program could not know where the old lines are now.

## 6. Virtual objects

```mermaid
flowchart LR
    USER[Map window] -->|places objects| WORLD[virtual_world.py]
    WORLD -->|as they were at the capture| DRAW[ar_view.py<br>draws them]
    CAM[Original picture] --> DRAW
    CAM --> LINES[detection.py<br>finds the lines]
    DRAW -->|only pixels| OBJ[object_detection.py<br>finds the objects]
    OBJ --> RULES[traffic_rules.py]
    LINES --> CTL[controller.py]
    RULES <--> CTL
    CTL -->|command| CAR[Simulated car]
    CTL -.->|what the car has seen| WORLD
```

**The car does not know the world.** The only way from the world to the controller goes through the pixels of the
picture. A test follows the imports of all modules that see and decide, and another one checks that an object
which is not drawn causes no reaction. The other direction is allowed: a light changes after the car has seen it.

**The delay stays visible.** Each picture gets the objects as they were when it was taken, not as they are when it
arrives 0.125 s later.

**How an object is found.** Lights are blue, people magenta and stripes turquoise. These strong colors almost
never appear in the pictures of the three races. The lowest pixel of an object touches the ground, and each ground
pixel belongs to one place, so this gives the distance. Then the height in the picture has to fit this distance.

**How far a light is along the lane.** Behind a bend the car cannot see the lane up to the light. But a turned
light looks narrower, and its closer edge looks higher. This gives the direction of the lane there. From the direct
distance and the two angles at its ends follows the length of the bent way. Two lights beside the same place are
a pair, and the lane goes through the middle between them.

**When it brakes.** The rules calculate where the car will be when the command takes effect, 2.3 cm for braking,
and a reserve of 3.5 cm. The stop comes out of `Controller.decide`, so the motion estimate knows about it.

**Where the real car is.** The simulator knows the place of its car. For the real one `localizer.py` finds it
with a particle filter:

1. The user clicks where the car stands. 600 guesses are spread around this place.
2. For each picture all guesses move as the car moved, by the commands and by the camera, each with another
   small random error.
3. Each guess says where on the board the visible borders and dashes would lie. Guesses that put them on the
   lines of the board are copied, and the others are dropped.
4. The mean of the guesses is the place. The car may drive if they are close together (3 cm), if the lines fit,
   and if both were so in 3 pictures in a row. The controller hears only yes or no, never the place itself.

If the place is not known, `Controller.decide` gives a stop in the state `WAIT`. Unlike in front of a red light,
the remembered lines get older then, because somebody may lift the car. Pictures without any line change nothing:
they neither prove a place nor disprove it.

**Threads.** The window runs in the main thread. The world has a lock, and its objects are never changed but
replaced, so a picture can be drawn from an older state without holding the lock.

## 7. Coordinates and units

- **Car:** (forward, right) in cm from the middle of the rear axle.
- **Board:** x along the long side and y down, in cm, as in a picture. Headings are in radians and
  grow clockwise.
- **Wheel:** 0 to 100, 50 is straight, one unit is 1.8 degrees. The wheels reach 42.1 to 60.8.
- **Speed:** 0 to 100 is a command, not cm/s. 20 is about 33 cm/s. See `REAL_SPEEDS` in `config.py`.
- **Time:** seconds. A CSV file starts at 0 with the first frame.
