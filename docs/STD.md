# Software Test Description (STD)

Test cases for the simulator, the video mode and the virtual objects of Race Ex4. The plan behind them is in [STP.md](STP.md), and
the results are in [test-report.md](test-report.md).

- Each test case has exactly one test function. TC-DOC-001 checks this.
- The docstring of the function starts with the number of the test case.
- Lengths are in cm and times in seconds, unless another unit is given. Steering is 0 to 100
  with 50 in the middle, and one unit is 1.8 degrees. Speed is 0 to 100, and 20 is about 33 cm/s.
- Run one test case with `python -m pytest <path>`. A test marked `slow` needs `-m slow`.

| Category | Test cases |
|---|---|
| 1. Unit and sanity | TC-UNIT-001 to TC-UNIT-013 |
| 1. Unit and sanity (race requirement) | TC-RACE-001 |
| 2. Road dimensions and geometry | TC-GEO-001 to TC-GEO-010 |
| 3. Steering and speed offsets | TC-OFF-001 to TC-OFF-010 |
| 4. Delays and latency | TC-LAT-001 to TC-LAT-007 |
| 5. Command overflow and stress | TC-STR-001 to TC-STR-008 |
| 6. PC hardware limits | TC-HW-001 to TC-HW-008 |
| 7. Logging accuracy and integrity | TC-LOG-001 to TC-LOG-013 |
| 8. Edge cases: reproducibility | TC-REP-001 to TC-REP-003 |
| 8. Edge cases: fail-safe stop | TC-SAFE-001 to TC-SAFE-004 |
| 8. Edge cases: documents | TC-DOC-001 |
| 9. Video replay | TC-VID-001 to TC-VID-006 |
| 10. Seeing virtual objects | TC-SEE-001 to TC-SEE-012 |
| 11. Map window | TC-MAP-001 to TC-MAP-012 |
| 12. Virtual world and driving | TC-AR-001 to TC-AR-024 |
| 13. Place of the real car | TC-LOC-001 to TC-LOC-008 |

## 1. Unit and sanity

### TC-UNIT-001: A new simulator stands still, with empty counters and queues

- **Test ID**: TC-UNIT-001
- **Title**: A new simulator stands still, with empty counters and queues
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Show that a run starts from a known state.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Build a simulator.
  2. Read state, counters and command queue.
  3. Take one picture.
- **Expected Result**: Speed 0, finite position, no laps, no departures, empty queue, picture of 640 x 360 with 3 colors.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_clean_initialization` (markers: unit)

### TC-UNIT-002: Building the simulator again resets state and random numbers

- **Test ID**: TC-UNIT-002
- **Title**: Building the simulator again resets state and random numbers
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Show that a rebuild is a full reset. The simulator has no `reset()`.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: Steering 60, speed 40, for 1 s
- **Step-by-Step Procedure**:
  1. Build a simulator, take a picture and drive.
  2. Build a second one.
  3. Compare its first picture with that of the first one.
- **Expected Result**: The state is back at the start and both first pictures are equal in every pixel.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_new_simulator_repeats_the_first_one` (markers: unit)

### TC-UNIT-003: Another noise seed changes the picture, and the old seed restores it

- **Test ID**: TC-UNIT-003
- **Title**: Another noise seed changes the picture, and the old seed restores it
- **Category**: 1. Unit and sanity
- **Priority**: Medium
- **Objective**: Show that the seed controls all noise.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: `NOISE_SEED` 1, 2, 1
- **Step-by-Step Procedure**:
  1. Take the first picture with each seed.
  2. Compare them.
- **Expected Result**: Seed 2 differs from seed 1. Seed 1 gives the same picture again.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_seed_controls_the_picture` (markers: unit)

### TC-UNIT-004: A running simulation ends quickly, without threads, and with a stop

- **Test ID**: TC-UNIT-004
- **Title**: A running simulation ends quickly, without threads, and with a stop
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Show that a run ends cleanly.
- **Preconditions**: Real clock, full pipeline.
- **Inputs/Parameters**: 0.5 s of driving
- **Step-by-Step Procedure**:
  1. Start the pipeline.
  2. Call `stop()`.
  3. Look at time, threads and the last command.
- **Expected Result**: Ends within 2 s, no thread is left, no error, the last command is a stop.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_graceful_shutdown` (markers: unit)

### TC-UNIT-005: Ten seconds of stop commands do not move the car at all

- **Test ID**: TC-UNIT-005
- **Title**: Ten seconds of stop commands do not move the car at all
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Find drift of a standing car.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: Stop command each second, 10 s
- **Step-by-Step Procedure**:
  1. Send stop commands.
  2. Compare the state with the start.
- **Expected Result**: The state is exactly the same.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_idle_car_stays_in_place` (markers: unit)

### TC-UNIT-006: Neutral steering covers speed times time, along the heading

- **Test ID**: TC-UNIT-006
- **Title**: Neutral steering covers speed times time, along the heading
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Check straight driving against speed x time.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: Steering 50, speed 20 (33 cm/s), heading 0.5 rad, 2 s
- **Step-by-Step Procedure**:
  1. Drive in steps of 10 ms.
  2. Compare with the calculation.
- **Expected Result**: Heading unchanged, position equal to the calculation.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_straight_kinematics` (markers: unit)

### TC-UNIT-007: Below 50 turns left and above 50 turns right, by the bicycle model

- **Test ID**: TC-UNIT-007
- **Title**: Below 50 turns left and above 50 turns right, by the bicycle model
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Check the sign and size of a turn.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: Steering 45 and 55, speed 20, 0.5 s
- **Step-by-Step Procedure**:
  1. Drive.
  2. Compare direction and turned angle with the bicycle model.
- **Expected Result**: 45 turns left, 55 turns right, by 80 to 100 percent of the ideal angle.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_turn_kinematics` (markers: unit)

### TC-UNIT-008: Steering and speed are limited to 0 to 100. Reverse is impossible

- **Test ID**: TC-UNIT-008
- **Title**: Steering and speed are limited to 0 to 100. Reverse is impossible
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Check the limits of a command.
- **Preconditions**: None
- **Inputs/Parameters**: (-1, 20), (101, 20), (1e9, -1e9), (50, 250)
- **Step-by-Step Procedure**:
  1. Make each command.
  2. Read steering and speed.
- **Expected Result**: Values are clamped to 0 to 100. A negative speed becomes 0.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_out_of_range_commands_are_clamped` (markers: unit)

### TC-UNIT-009: A command with NaN cannot be made

- **Test ID**: TC-UNIT-009
- **Title**: A command with NaN cannot be made
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Keep NaN out of the physics.
- **Preconditions**: None
- **Inputs/Parameters**: NaN as steering, as speed, and as both
- **Step-by-Step Procedure**:
  1. Make each command.
- **Expected Result**: `ValueError` each time.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_nan_is_rejected` (markers: unit)

### TC-UNIT-010: An infinite speed is rejected, or at least does not drive the car

- **Test ID**: TC-UNIT-010
- **Title**: An infinite speed is rejected, or at least does not drive the car
- **Category**: 1. Unit and sanity
- **Priority**: Medium
- **Objective**: Keep an infinite speed from becoming full speed.
- **Preconditions**: None
- **Inputs/Parameters**: Steering 50, speed infinity
- **Step-by-Step Procedure**:
  1. Make the command.
- **Expected Result**: It is rejected, or its speed is 0.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_infinite_speed_is_not_full_speed` (markers: unit)

### TC-UNIT-011: State stays finite and physically possible for every step size

- **Test ID**: TC-UNIT-011
- **Title**: State stays finite and physically possible for every step size
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Show that the physics is stable for every time step.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: Steps of 1, 10, 33, 100, 500 and 1000 ms, steering 0, 50 and 100, speed 100, 10 s
- **Step-by-Step Procedure**:
  1. Drive for 10 s with each pair.
  2. Check every state.
- **Expected Result**: All values finite, speed 0 to 95 cm/s, distance and turned angle within what is physically possible.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_time_steps_do_not_explode` (markers: unit)

### TC-UNIT-012: The same drive ends within 0.5 cm for every rate of calls

- **Test ID**: TC-UNIT-012
- **Title**: The same drive ends within 0.5 cm for every rate of calls
- **Category**: 1. Unit and sanity
- **Priority**: Medium
- **Objective**: Measure how much the result depends on how often the simulator is called.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 30, 60, 100 and 1000 calls per second against 500, steering 58, speed 40, 2 s
- **Step-by-Step Procedure**:
  1. Drive once at each rate.
  2. Compare the end positions.
- **Expected Result**: Less than 0.5 cm apart.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_result_hardly_depends_on_the_frame_schedule` (markers: unit)

### TC-UNIT-013: The lap length and the default turn speed allow a lap in a minute

- **Test ID**: TC-UNIT-013
- **Title**: The lap length and the default turn speed allow a lap in a minute
- **Category**: 1. Unit and sanity
- **Priority**: High
- **Objective**: Show that the geometry allows the required lap time.
- **Preconditions**: The geometry file of the board is in `src/tracks/`.
- **Inputs/Parameters**: All boards, speed 20 less the loss in a full right turn
- **Step-by-Step Procedure**:
  1. Divide lap length by speed.
- **Expected Result**: Under 60 s on every board.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_loop_is_possible_in_a_minute` (markers: unit)

## 1. Unit and sanity (race requirement)

### TC-RACE-001: One full lap in a minute, with at most two wheels outside for a second

- **Test ID**: TC-RACE-001
- **Title**: One full lap in a minute, with at most two wheels outside for a second
- **Category**: 1. Unit and sanity (race requirement)
- **Priority**: Critical
- **Objective**: Check the main requirement of the assignment.
- **Preconditions**: Closed loop: simulated camera, real detector and controller, measured delays.
- **Inputs/Parameters**: All six boards, default speed 20
- **Step-by-Step Procedure**:
  1. Drive until one lap is done or 60 s are over.
  2. Count the wheels outside the lane in every frame.
- **Expected Result**: One lap in under 60 s. At most two wheels are outside at the same time, for at most 1 s (FR-008). Known limit: 3 wheels in the left half turn of board 1.
- **Automation Status**: Automated, `tests/test_sanity_unit.py::test_autonomous_lap_inside_the_lane` (markers: integration, unit)

## 2. Road dimensions and geometry

### TC-GEO-001: Boards have the written size, and a lap is about 2.7 to 3.3 m

- **Test ID**: TC-GEO-001
- **Title**: Boards have the written size, and a lap is about 2.7 to 3.3 m
- **Category**: 2. Road dimensions and geometry
- **Priority**: High
- **Objective**: Check the board sizes.
- **Preconditions**: The geometry file of the board is in `src/tracks/`.
- **Inputs/Parameters**: Boards 1, 2, 4, 5, printed (100 x 70 cm) and white (160 x 60 cm)
- **Step-by-Step Procedure**:
  1. Load the board.
  2. Read size and lap length.
- **Expected Result**: Size as written, lap length 260 to 330 cm.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_board_size_and_lap_length` (markers: unit)

### TC-GEO-002: All three lines are finite, on the board and ordered clockwise

- **Test ID**: TC-GEO-002
- **Title**: All three lines are finite, on the board and ordered clockwise
- **Category**: 2. Road dimensions and geometry
- **Priority**: High
- **Objective**: Check the line coordinates.
- **Preconditions**: The geometry file of the board is in `src/tracks/`.
- **Inputs/Parameters**: Dashed line, inner and outer border of each board
- **Step-by-Step Procedure**:
  1. Check that values are finite and on the board.
  2. Calculate the oriented area.
- **Expected Result**: All points on the board, all lines clockwise.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_lines_are_valid_and_clockwise` (markers: unit)

### TC-GEO-003: The lane is 10 to 23 cm wide everywhere, between the line middles

- **Test ID**: TC-GEO-003
- **Title**: The lane is 10 to 23 cm wide everywhere, between the line middles
- **Category**: 2. Road dimensions and geometry
- **Priority**: High
- **Objective**: Check the lane width.
- **Preconditions**: The geometry file of the board is in `src/tracks/`.
- **Inputs/Parameters**: A point for each cm of the lap
- **Step-by-Step Procedure**:
  1. Add the distances from the dashed line to both borders.
- **Expected Result**: 10 to 23 cm everywhere, between the middles of the lines.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_lane_width` (markers: unit)

### TC-GEO-004: On the dashed line, each side has at least 2 cm between wheel and border

- **Test ID**: TC-GEO-004
- **Title**: On the dashed line, each side has at least 2 cm between wheel and border
- **Category**: 2. Road dimensions and geometry
- **Priority**: High
- **Objective**: Check that the car fits.
- **Preconditions**: The geometry file of the board is in `src/tracks/`.
- **Inputs/Parameters**: Largest car width 3.2 cm (rear wheels)
- **Step-by-Step Procedure**:
  1. Take the distance from the dashed line to each border.
  2. Subtract half the car width.
- **Expected Result**: At least 2 cm free on each side.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_car_fits_in_the_lane` (markers: unit)

### TC-GEO-005: The dashed line closes after 360 degrees and never bends below 7 cm

- **Test ID**: TC-GEO-005
- **Title**: The dashed line closes after 360 degrees and never bends below 7 cm
- **Category**: 2. Road dimensions and geometry
- **Priority**: Medium
- **Objective**: Check the curvature of the dashed line.
- **Preconditions**: The geometry file of the board is in `src/tracks/`.
- **Inputs/Parameters**: Window of 12 cm
- **Step-by-Step Procedure**:
  1. Add up all changes of direction.
  2. Find the tightest bend.
- **Expected Result**: 360 degrees in total, no radius below 7 cm. The car itself needs 11.3 cm to the right and 15.9 cm to the left.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_curvature_is_bounded` (markers: unit)

### TC-GEO-006: The dashed line is in the lane. Points 1 cm beyond a border are not

- **Test ID**: TC-GEO-006
- **Title**: The dashed line is in the lane. Points 1 cm beyond a border are not
- **Category**: 2. Road dimensions and geometry
- **Priority**: High
- **Objective**: Check the lane test on both sides of the lane.
- **Preconditions**: The geometry file of the board is in `src/tracks/`.
- **Inputs/Parameters**: Points on the dashed line, and points 1 cm beyond each border
- **Step-by-Step Procedure**:
  1. Call `Track.contains` for each point.
- **Expected Result**: True on the dashed line, false beyond a border.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_inside_and_outside_are_told_apart` (markers: unit)

### TC-GEO-007: The lane counts as left when a wheel edge passes the middle of the line

- **Test ID**: TC-GEO-007
- **Title**: The lane counts as left when a wheel edge passes the middle of the line
- **Category**: 2. Road dimensions and geometry
- **Priority**: High
- **Objective**: Check where a departure begins.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: Sideways offsets of 0 to 9 cm in steps of 0.02 cm, to both sides
- **Step-by-Step Procedure**:
  1. Move the car sideways until it counts as outside.
  2. Measure the wheel edge against the border.
- **Expected Result**: The wheel edge is at most 0.03 cm past the middle of the line.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_departure_is_found_at_the_border` (markers: unit)

### TC-GEO-008: Two trips over the border are two departures, whatever their length

- **Test ID**: TC-GEO-008
- **Title**: Two trips over the border are two departures, whatever their length
- **Category**: 2. Road dimensions and geometry
- **Priority**: High
- **Objective**: Check the departure counter.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: States: inside, outside, outside, inside, outside
- **Step-by-Step Procedure**:
  1. Place the car in each state for 0.1 s.
  2. Read the counter.
- **Expected Result**: 2 departures.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_every_departure_is_counted_once` (markers: unit)

### TC-GEO-009: Straight ahead off the board is one departure, and never a lap

- **Test ID**: TC-GEO-009
- **Title**: Straight ahead off the board is one departure, and never a lap
- **Category**: 2. Road dimensions and geometry
- **Priority**: Medium
- **Objective**: Check a car that leaves the board. The simulator has no wall there.
- **Preconditions**: The geometry file of the board is in `src/tracks/`.
- **Inputs/Parameters**: Steering 50, speed 60, 5 s
- **Step-by-Step Procedure**:
  1. Drive straight ahead off the board.
- **Expected Result**: Counted as outside, at least 1 departure, 0 laps.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_car_that_drives_off_the_board_gets_no_lap` (markers: unit)

### TC-GEO-010: The car starts on the dashed line, along it and with all wheels inside

- **Test ID**: TC-GEO-010
- **Title**: The car starts on the dashed line, along it and with all wheels inside
- **Category**: 2. Road dimensions and geometry
- **Priority**: High
- **Objective**: Check the starting position.
- **Preconditions**: The geometry file of the board is in `src/tracks/`.
- **Inputs/Parameters**: Start at 0, 25 and 50 percent of the lap, and 10 cm beyond a full lap
- **Step-by-Step Procedure**:
  1. Build a simulator at each start.
  2. Compare position and heading with the dashed line.
- **Expected Result**: On the line, along it, all wheels inside.
- **Automation Status**: Automated, `tests/test_road_geometry.py::test_spawn_is_on_the_line_and_aligned` (markers: unit)

## 3. Steering and speed offsets

### TC-OFF-001: With steering 50 the car stays exactly on a straight line for 10 s

- **Test ID**: TC-OFF-001
- **Title**: With steering 50 the car stays exactly on a straight line for 10 s
- **Category**: 3. Steering and speed offsets
- **Priority**: High
- **Objective**: Show that neutral steering has no drift.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: Steering 50, speed 20, 10 s
- **Step-by-Step Procedure**:
  1. Drive.
  2. Read the largest sideways distance.
- **Expected Result**: Exactly 0.
- **Automation Status**: Automated, `tests/test_offsets.py::test_neutral_steering_does_not_drift` (markers: unit)

### TC-OFF-002: A constant steering bias gives the arc of the bicycle model

- **Test ID**: TC-OFF-002
- **Title**: A constant steering bias gives the arc of the bicycle model
- **Category**: 3. Steering and speed offsets
- **Priority**: High
- **Objective**: Check a constant steering bias.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: Bias of -5, -2, -1, 1, 2 and 5 units
- **Step-by-Step Procedure**:
  1. Add the bias in the link.
  2. Send steering 50 for 2 s.
  3. Compare turned angle and distance with the model.
- **Expected Result**: Turns to the side of the bias, within 5 percent of the arc of the model.
- **Automation Status**: Automated, `tests/test_offsets.py::test_constant_bias_turns_the_car_by_the_model` (markers: unit)

### TC-OFF-003: Random steering errors around zero bend a 1 m run by less than 10 cm

- **Test ID**: TC-OFF-003
- **Title**: Random steering errors around zero bend a 1 m run by less than 10 cm
- **Category**: 3. Steering and speed offsets
- **Priority**: Medium
- **Objective**: Check random steering errors.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: Normal errors, mean 0, deviation 2 units, seeds 0 to 4, 3 s
- **Step-by-Step Procedure**:
  1. Drive with each seed.
  2. Drive again with the same seed.
- **Expected Result**: Less than 10 cm sideways in about 1 m, and the same path again.
- **Automation Status**: Automated, `tests/test_offsets.py::test_random_bias_without_a_mean_stays_small` (markers: unit)

### TC-OFF-004: A slower or faster car settles at the scaled speed

- **Test ID**: TC-OFF-004
- **Title**: A slower or faster car settles at the scaled speed
- **Category**: 3. Steering and speed offsets
- **Priority**: High
- **Objective**: Check a car that is slower or faster than measured.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: Factor 0.5, 0.8, 1.0, 1.2 and 1.5
- **Step-by-Step Procedure**:
  1. Drive for 5 s from standstill.
  2. Read the speed.
- **Expected Result**: 33 cm/s times the factor.
- **Automation Status**: Automated, `tests/test_offsets.py::test_speed_error_scales_the_real_speed` (markers: unit)

### TC-OFF-005: More speed command never means less speed. 20 gives 33 and 100 gives 95

- **Test ID**: TC-OFF-005
- **Title**: More speed command never means less speed. 20 gives 33 and 100 gives 95
- **Category**: 3. Steering and speed offsets
- **Priority**: High
- **Objective**: Check the speed table.
- **Preconditions**: None
- **Inputs/Parameters**: 401 commands from 0 to 100
- **Step-by-Step Procedure**:
  1. Convert each command to cm/s.
- **Expected Result**: Always rising. 0 gives 0, 20 gives 33, 100 gives 95 cm/s.
- **Automation Status**: Automated, `tests/test_offsets.py::test_speed_table_is_monotonic_and_matches_the_measurements` (markers: unit)

### TC-OFF-006: Records that low commands move the simulated car, in proportion

- **Test ID**: TC-OFF-006
- **Title**: Records that low commands move the simulated car, in proportion
- **Category**: 3. Steering and speed offsets
- **Priority**: Medium
- **Objective**: Record that the simulator has no dead zone.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: Speed 1, 5, 10 and 14
- **Step-by-Step Procedure**:
  1. Drive for 3 s.
  2. Read the speed.
- **Expected Result**: The car moves at 1.13 cm/s for each unit. The real motor almost stalls at 15. See the limitations in the report.
- **Automation Status**: Automated, `tests/test_offsets.py::test_simulator_has_no_stall_at_low_speed` (markers: unit)

### TC-OFF-007: Full left is wider than full right. A small angle is within 10 percent

- **Test ID**: TC-OFF-007
- **Title**: Full left is wider than full right. A small angle is within 10 percent
- **Category**: 3. Steering and speed offsets
- **Priority**: High
- **Objective**: Check the difference between left and right.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: 5 and 50 units to each side, speed 20, 1 s
- **Step-by-Step Procedure**:
  1. Drive to the left and to the right.
  2. Compare the turned angles.
- **Expected Result**: At 5 units within 10 percent. At full steering the ratio of the measured radii, within 3 percent.
- **Automation Status**: Automated, `tests/test_offsets.py::test_left_and_right_differ_as_measured` (markers: unit)

### TC-OFF-008: Below 42.1 and above 60.8 more steering changes nothing

- **Test ID**: TC-OFF-008
- **Title**: Below 42.1 and above 60.8 more steering changes nothing
- **Category**: 3. Steering and speed offsets
- **Priority**: High
- **Objective**: Check the limits of the wheels.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: 42 and 25 against 0. 61 and 75 against 100.
- **Step-by-Step Procedure**:
  1. Compare wheel angle and path.
- **Expected Result**: Equal. The limits are 14.1 degrees left and 19.5 degrees right.
- **Automation Status**: Automated, `tests/test_offsets.py::test_wheels_saturate_beyond_their_reach` (markers: unit)

### TC-OFF-009: Steering and speed errors together give the arc of the model over 3 s

- **Test ID**: TC-OFF-009
- **Title**: Steering and speed errors together give the arc of the model over 3 s
- **Category**: 3. Steering and speed offsets
- **Priority**: Medium
- **Objective**: Check both errors together on a long run.
- **Preconditions**: None. The car model is called directly.
- **Inputs/Parameters**: Bias 0.5 and -1, speed factor 0.8 and 1.2, 3 s
- **Step-by-Step Procedure**:
  1. Drive with steering 50 plus the bias.
  2. Compare the sideways drift with the arc.
- **Expected Result**: Within 3 percent.
- **Automation Status**: Automated, `tests/test_offsets.py::test_combined_offset_drift_on_a_long_straight` (markers: unit)

### TC-OFF-010: The program still drives a clean lap on the long white board

- **Test ID**: TC-OFF-010
- **Title**: The program still drives a clean lap on the long white board
- **Category**: 3. Steering and speed offsets
- **Priority**: High
- **Objective**: Check that the camera loop corrects unknown errors.
- **Preconditions**: The long white board, closed loop with the real detector and controller. The fault is added in the link, so the program does not know about it.
- **Inputs/Parameters**: Bias -1 and 1 unit, speed factor 0.8 and 1.2
- **Step-by-Step Procedure**:
  1. Drive one lap.
  2. Count departures.
- **Expected Result**: Full lap in 60 s without a departure.
- **Automation Status**: Automated, `tests/test_offsets.py::test_controller_corrects_offsets_it_does_not_know` (markers: integration, slow, unit)

## 4. Delays and latency

### TC-LAT-001: A command acts after its delay, at most two physics steps later

- **Test ID**: TC-LAT-001
- **Title**: A command acts after its delay, at most two physics steps later
- **Category**: 4. Delays and latency
- **Priority**: High
- **Objective**: Check the delay of commands.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 0, 50, 150, 300, 500 and 1000 ms
- **Step-by-Step Procedure**:
  1. Send a drive command.
  2. Advance by 10 ms until the car moves.
- **Expected Result**: It moves after the delay, at most 2 steps later.
- **Automation Status**: Automated, `tests/test_delays.py::test_fixed_delay_is_exact` (markers: unit)

### TC-LAT-002: Frames older than 0.3 s never drive the car. Newer ones do

- **Test ID**: TC-LAT-002
- **Title**: Frames older than 0.3 s never drive the car. Newer ones do
- **Category**: 4. Delays and latency
- **Priority**: Critical
- **Objective**: Check that old frames never drive the car.
- **Preconditions**: Real clock, full pipeline.
- **Inputs/Parameters**: Video delay of 0, 50, 150, 400 and 600 ms
- **Step-by-Step Procedure**:
  1. Run for 0.8 s plus the delay.
  2. Look at every command that was sent.
- **Expected Result**: It drives up to 150 ms. At 400 and 600 ms only stops are sent.
- **Automation Status**: Automated, `tests/test_delays.py::test_video_delay_against_the_freshness_window` (markers: integration)

### TC-LAT-003: With a varying delay every command is used, in the order of sending

- **Test ID**: TC-LAT-003
- **Title**: With a varying delay every command is used, in the order of sending
- **Category**: 4. Delays and latency
- **Priority**: Medium
- **Objective**: Check a varying delay.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: Uniform 0 to 200 ms, and normal 100 ms with deviation 40 ms, seed 7, 100 commands
- **Step-by-Step Procedure**:
  1. Send 20 commands per second.
  2. Note which command moves the car.
- **Expected Result**: Order of sending kept, last command in force, queue empty, state finite.
- **Automation Status**: Automated, `tests/test_delays.py::test_jitter_loses_no_command_and_keeps_the_order` (markers: unit)

### TC-LAT-004: The newest command stays in force after an older one arrives later

- **Test ID**: TC-LAT-004
- **Title**: The newest command stays in force after an older one arrives later
- **Category**: 4. Delays and latency
- **Priority**: High
- **Objective**: Check commands that arrive in the wrong order.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: Full speed with 500 ms extra delay, then a stop without extra delay
- **Step-by-Step Procedure**:
  1. Send both.
  2. Advance to 2 s.
- **Expected Result**: The stop is in force at the end.
- **Automation Status**: Automated, `tests/test_delays.py::test_old_command_that_arrives_late_does_not_win` (markers: unit)

### TC-LAT-005: At 20 repeats per second, lost packets delay a drive by under 0.5 s

- **Test ID**: TC-LAT-005
- **Title**: At 20 repeats per second, lost packets delay a drive by under 0.5 s
- **Category**: 4. Delays and latency
- **Priority**: High
- **Objective**: Check lost packets.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 10, 30 and 50 percent loss, seed 3, 20 repeats per second, 2 s
- **Step-by-Step Procedure**:
  1. Drive with and without loss.
  2. Compare the end states.
- **Expected Result**: At most 0.5 s of driving apart, speeds within 5 percent.
- **Automation Status**: Automated, `tests/test_delays.py::test_lost_commands_are_covered_by_the_repeats` (markers: unit)

### TC-LAT-006: While commands wait, the physics goes on in steps of at most 10 ms

- **Test ID**: TC-LAT-006
- **Title**: While commands wait, the physics goes on in steps of at most 10 ms
- **Category**: 4. Delays and latency
- **Priority**: High
- **Objective**: Check that waiting commands do not disturb the physics.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: Extra delay of 0, 0.5 and 2 s
- **Step-by-Step Procedure**:
  1. Advance 30 frames.
  2. Note every physics step.
- **Expected Result**: Steps add up to 1 s, none is longer than 10 ms, 120 to 150 steps.
- **Automation Status**: Automated, `tests/test_delays.py::test_physics_steps_do_not_depend_on_the_command_delay` (markers: unit)

### TC-LAT-007: A clean lap on the long white board with up to 150 ms of extra delay

- **Test ID**: TC-LAT-007
- **Title**: A clean lap on the long white board with up to 150 ms of extra delay
- **Category**: 4. Delays and latency
- **Priority**: High
- **Objective**: Find out how much unknown delay the driving stands.
- **Preconditions**: The long white board, closed loop with the real detector and controller. The fault is added in the link, so the program does not know about it.
- **Inputs/Parameters**: 0, 50, 100 and 150 ms more than the program expects
- **Step-by-Step Procedure**:
  1. Drive one lap.
  2. Count departures.
- **Expected Result**: Full lap in 60 s without a departure.
- **Automation Status**: Automated, `tests/test_delays.py::test_controller_tolerates_unknown_delay` (markers: integration, slow)

## 5. Command overflow and stress

### TC-STR-001: Up to 5000 commands per second are all handled, and the last one wins

- **Test ID**: TC-STR-001
- **Title**: Up to 5000 commands per second are all handled, and the last one wins
- **Category**: 5. Command overflow and stress
- **Priority**: High
- **Objective**: Check a flood of commands.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 100, 1000 and 5000 commands per second, 2 s
- **Step-by-Step Procedure**:
  1. Flood while frames are taken at 30 per second.
  2. Send a last command.
- **Expected Result**: Queue stays as long as delay plus frame time allows, and is empty at the end. The last command is in force.
- **Automation Status**: Automated, `tests/test_stress_overflow.py::test_flood_of_commands` (markers: stress)

### TC-STR-002: 100,000 waiting commands are used up in one step, in under a second

- **Test ID**: TC-STR-002
- **Title**: 100,000 waiting commands are used up in one step, in under a second
- **Category**: 5. Command overflow and stress
- **Priority**: Medium
- **Objective**: Check a backlog after a stall.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 100,000 commands, then a stop
- **Step-by-Step Procedure**:
  1. Send without advancing.
  2. Advance by 0.1 s.
- **Expected Result**: Used up in under 1 s, the car stands.
- **Automation Status**: Automated, `tests/test_stress_overflow.py::test_backlog_after_a_stall_is_worked_off` (markers: stress)

### TC-STR-003: 20,000 commands in 4 s of driving keep less than 1 MB of memory

- **Test ID**: TC-STR-003
- **Title**: 20,000 commands in 4 s of driving keep less than 1 MB of memory
- **Category**: 5. Command overflow and stress
- **Priority**: High
- **Objective**: Find a memory leak under load.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 5000 commands per second, 4 s
- **Step-by-Step Procedure**:
  1. Measure memory before and after with `tracemalloc`.
- **Expected Result**: Growth under 1 MB.
- **Automation Status**: Automated, `tests/test_stress_overflow.py::test_flood_leaves_no_memory_behind` (markers: stress)

### TC-STR-004: Missing values and wrong types cannot become a command

- **Test ID**: TC-STR-004
- **Title**: Missing values and wrong types cannot become a command
- **Category**: 5. Command overflow and stress
- **Priority**: High
- **Objective**: Check wrong values for a command.
- **Preconditions**: None
- **Inputs/Parameters**: No value, one value, text, None, list, dict, bytes
- **Step-by-Step Procedure**:
  1. Make a command with each payload.
- **Expected Result**: `TypeError` or `ValueError`.
- **Automation Status**: Automated, `tests/test_stress_overflow.py::test_malformed_values_make_no_command` (markers: stress)

### TC-STR-005: A wrong object is refused by send, and does not break the physics later

- **Test ID**: TC-STR-005
- **Title**: A wrong object is refused by send, and does not break the physics later
- **Category**: 5. Command overflow and stress
- **Priority**: Medium
- **Objective**: Check wrong objects at the entrance of the simulator.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: None, text, tuple, dict
- **Step-by-Step Procedure**:
  1. Send a good command, then the wrong object.
  2. Advance by 0.5 s if it was accepted.
- **Expected Result**: `send` refuses it. The physics never crashes later.
- **Automation Status**: Automated, `tests/test_stress_overflow.py::test_simulator_refuses_what_is_no_command` (markers: stress)

### TC-STR-006: Alternating full steering keeps the state finite and the car on course

- **Test ID**: TC-STR-006
- **Title**: Alternating full steering keeps the state finite and the car on course
- **Category**: 5. Command overflow and stress
- **Priority**: Medium
- **Objective**: Check sudden steering changes.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 0 and 100 in turn, 30 and 1000 per second, 3 s
- **Step-by-Step Procedure**:
  1. Flood.
  2. Check the state.
- **Expected Result**: Finite, and turned no more than a constant full turn.
- **Automation Status**: Automated, `tests/test_stress_overflow.py::test_full_left_and_full_right_in_turn` (markers: stress)

### TC-STR-007: Alternating 0 and 100 keeps the speed between 0 and 95 cm/s

- **Test ID**: TC-STR-007
- **Title**: Alternating 0 and 100 keeps the speed between 0 and 95 cm/s
- **Category**: 5. Command overflow and stress
- **Priority**: Medium
- **Objective**: Check sudden speed changes.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 0 and 100 in turn, 30 and 1000 per second, 3 s
- **Step-by-Step Procedure**:
  1. Flood.
  2. Note the speed at each frame.
- **Expected Result**: Always 0 to 95 cm/s.
- **Automation Status**: Automated, `tests/test_stress_overflow.py::test_stop_and_full_speed_in_turn` (markers: stress)

### TC-STR-008: Four threads send without a pause, and frames still arrive in order

- **Test ID**: TC-STR-008
- **Title**: Four threads send without a pause, and frames still arrive in order
- **Category**: 5. Command overflow and stress
- **Priority**: High
- **Objective**: Check several senders at once.
- **Preconditions**: Real clock.
- **Inputs/Parameters**: 4 threads, each up to 2000 commands per second
- **Step-by-Step Procedure**:
  1. Read 20 frames while the threads send.
  2. Stop them and advance by 1 s.
- **Expected Result**: No error, frames 1 to 20 in order, queue empty.
- **Automation Status**: Automated, `tests/test_stress_overflow.py::test_many_threads_send_while_the_car_drives` (markers: stress)

## 6. PC hardware limits

### TC-HW-001: Without a window the simulator runs at least 1.5 times faster than reality

- **Test ID**: TC-HW-001
- **Title**: Without a window the simulator runs at least 1.5 times faster than reality
- **Category**: 6. PC hardware limits
- **Priority**: High
- **Objective**: Measure the real-time factor without a window.
- **Preconditions**: Real clock. No other heavy program runs.
- **Inputs/Parameters**: 5 s simulated, one picture per frame
- **Step-by-Step Procedure**:
  1. Run as fast as possible.
  2. Divide simulated by real time.
- **Expected Result**: At least 1.5.
- **Automation Status**: Automated, `tests/test_hardware_limits.py::test_real_time_factor` (markers: hardware)

### TC-HW-002: Frames come at 30 per second, within 5 percent, over 3 seconds

- **Test ID**: TC-HW-002
- **Title**: Frames come at 30 per second, within 5 percent, over 3 seconds
- **Category**: 6. PC hardware limits
- **Priority**: High
- **Objective**: Check the frame rate.
- **Preconditions**: Real clock. No other heavy program runs.
- **Inputs/Parameters**: 91 frames
- **Step-by-Step Procedure**:
  1. Read the frames.
  2. Divide by the time.
- **Expected Result**: 30 per second, within 5 percent.
- **Automation Status**: Automated, `tests/test_hardware_limits.py::test_frame_rate_in_real_time` (markers: hardware)

### TC-HW-003: Ten new simulators, each driven for a second, keep less than 1 MB

- **Test ID**: TC-HW-003
- **Title**: Ten new simulators, each driven for a second, keep less than 1 MB
- **Category**: 6. PC hardware limits
- **Priority**: Medium
- **Objective**: Find a leak over resets.
- **Preconditions**: None
- **Inputs/Parameters**: 10 simulators, 1 s of driving each
- **Step-by-Step Procedure**:
  1. Measure memory before and after with `tracemalloc`.
- **Expected Result**: Growth under 1 MB.
- **Automation Status**: Automated, `tests/test_hardware_limits.py::test_repeated_resets_leak_nothing` (markers: hardware)

### TC-HW-004: The kept results of a 60 s race stay below 250 MB

- **Test ID**: TC-HW-004
- **Title**: The kept results of a 60 s race stay below 250 MB
- **Category**: 6. PC hardware limits
- **Priority**: Medium
- **Objective**: Measure the memory that a run keeps for each frame.
- **Preconditions**: None
- **Inputs/Parameters**: 30 pictures
- **Step-by-Step Procedure**:
  1. Keep the detections, as the pipeline does.
  2. Scale to 60 s at 30 frames per second.
- **Expected Result**: Under 250 MB for a race.
- **Automation Status**: Automated, `tests/test_hardware_limits.py::test_memory_kept_for_each_frame` (markers: hardware)

### TC-HW-005: With 60 ms for each picture the rate drops, frames stay fresh, and it recovers

- **Test ID**: TC-HW-005
- **Title**: With 60 ms for each picture the rate drops, frames stay fresh, and it recovers
- **Category**: 6. PC hardware limits
- **Priority**: High
- **Objective**: Check slow pictures.
- **Preconditions**: Real clock. No other heavy program runs.
- **Inputs/Parameters**: 60 ms more for each of the first pictures
- **Step-by-Step Procedure**:
  1. Read 15 slow frames, then 35 normal ones.
- **Expected Result**: Lower rate, at most 6 frames on the way, none older than 0.3 s, then 30 per second again.
- **Automation Status**: Automated, `tests/test_hardware_limits.py::test_slow_pictures_do_not_pile_up` (markers: hardware)

### TC-HW-006: With every CPU core busy, frames stay in order and do not get older

- **Test ID**: TC-HW-006
- **Title**: With every CPU core busy, frames stay in order and do not get older
- **Category**: 6. PC hardware limits
- **Priority**: High
- **Objective**: Check a busy computer.
- **Preconditions**: Real clock. No other heavy program runs.
- **Inputs/Parameters**: One endless loop for each CPU core
- **Step-by-Step Procedure**:
  1. Read 60 frames under load.
  2. Compare frame ages at the beginning and the end.
- **Expected Result**: In order, at least 10 per second, ages do not grow by 50 ms.
- **Automation Status**: Automated, `tests/test_hardware_limits.py::test_other_programs_that_use_the_cpu` (markers: hardware)

### TC-HW-007: Simulator, detection and control in real time need less than 2 cores

- **Test ID**: TC-HW-007
- **Title**: Simulator, detection and control in real time need less than 2 cores
- **Category**: 6. PC hardware limits
- **Priority**: Medium
- **Objective**: Measure the CPU use.
- **Preconditions**: `psutil` is installed, or the test is skipped. Real clock. No other heavy program runs.
- **Inputs/Parameters**: 10 s of autonomous driving
- **Step-by-Step Procedure**:
  1. Read the CPU use of the process every 2 s.
  2. Take the median of the five readings.
- **Expected Result**: Under 200 percent of one core.
- **Automation Status**: Automated, `tests/test_hardware_limits.py::test_cpu_use_of_the_whole_program` (markers: hardware)

### TC-HW-008: A minute of driving keeps the frame rate, and memory stays below 400 MB more

- **Test ID**: TC-HW-008
- **Title**: A minute of driving keeps the frame rate, and memory stays below 400 MB more
- **Category**: 6. PC hardware limits
- **Priority**: Medium
- **Objective**: Soak test.
- **Preconditions**: `psutil` is installed, or the test is skipped. Real clock. No other heavy program runs.
- **Inputs/Parameters**: 60 s of autonomous driving
- **Step-by-Step Procedure**:
  1. Compare process memory before and after.
  2. Count frames.
- **Expected Result**: At least 95 percent of 1800 frames, growth under 400 MB.
- **Automation Status**: Automated, `tests/test_hardware_limits.py::test_one_minute_in_real_time` (markers: hardware, slow)

## 7. Logging accuracy and integrity

### TC-LOG-001: A run saves two playable videos, three tables, a summary and settings

- **Test ID**: TC-LOG-001
- **Title**: A run saves two playable videos, three tables, a summary and settings
- **Category**: 7. Logging accuracy and integrity
- **Priority**: Critical
- **Objective**: Check that a run leaves all its files.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. List the files.
  2. Read a frame of each video.
- **Expected Result**: `original.mp4`, `overlay.mp4`, `frames.csv`, `timing.csv`, `turns.csv`, `summary.txt`, `metadata.json`. Videos are 640 x 360.
- **Automation Status**: Automated, `tests/test_logging.py::test_run_saves_valid_files` (markers: integration)

### TC-LOG-002: frames.csv has one row for each frame of both videos

- **Test ID**: TC-LOG-002
- **Title**: frames.csv has one row for each frame of both videos
- **Category**: 7. Logging accuracy and integrity
- **Priority**: Critical
- **Objective**: Compare rows and video frames.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Count the rows and the frames of both videos.
- **Expected Result**: Three equal numbers.
- **Automation Status**: Automated, `tests/test_logging.py::test_rows_match_the_video_frames` (markers: integration)

### TC-LOG-003: The columns are time, frame, wheel, speed, with numbers from 0 to 100

- **Test ID**: TC-LOG-003
- **Title**: The columns are time, frame, wheel, speed, with numbers from 0 to 100
- **Category**: 7. Logging accuracy and integrity
- **Priority**: High
- **Objective**: Check the format of the table.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Read the header and every value.
- **Expected Result**: `time, frame, wheel, speed`. Wheel and speed from 0 to 100.
- **Automation Status**: Automated, `tests/test_logging.py::test_table_format` (markers: integration)

### TC-LOG-004: Times start at 0 and increase, and no frame number is missing

- **Test ID**: TC-LOG-004
- **Title**: Times start at 0 and increase, and no frame number is missing
- **Category**: 7. Logging accuracy and integrity
- **Priority**: High
- **Objective**: Check the times and frame numbers.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Read both columns.
- **Expected Result**: Times start at 0 and rise. Numbers have no gap.
- **Automation Status**: Automated, `tests/test_logging.py::test_times_increase_without_gaps` (markers: integration)

### TC-LOG-005: 1000 command changes per second do not damage or misplace a row

- **Test ID**: TC-LOG-005
- **Title**: 1000 command changes per second do not damage or misplace a row
- **Category**: 7. Logging accuracy and integrity
- **Priority**: High
- **Objective**: Check the table under many commands.
- **Preconditions**: None. The report functions are called directly.
- **Inputs/Parameters**: 300 frames, 11,000 command changes at 1000 per second
- **Step-by-Step Procedure**:
  1. Write the table.
  2. Look up the command in force for each frame.
- **Expected Result**: 300 rows, each with the right command.
- **Automation Status**: Automated, `tests/test_logging.py::test_table_is_complete_with_many_commands` (markers: integration, stress)

### TC-LOG-006: At normal load, table and video differ by less than 0.15 s at the end

- **Test ID**: TC-LOG-006
- **Title**: At normal load, table and video differ by less than 0.15 s at the end
- **Category**: 7. Logging accuracy and integrity
- **Priority**: High
- **Objective**: Compare table time with video time.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Compare the last time with frames divided by frame rate.
- **Expected Result**: 30 frames per second, difference under 0.15 s.
- **Automation Status**: Automated, `tests/test_logging.py::test_table_and_video_last_equally_long` (markers: integration)

### TC-LOG-007: With 60 ms for each picture, the video still plays at the true speed

- **Test ID**: TC-LOG-007
- **Title**: With 60 ms for each picture, the video still plays at the true speed
- **Category**: 7. Logging accuracy and integrity
- **Priority**: High
- **Objective**: The same on a slow computer.
- **Preconditions**: A run of its own, 2.5 s.
- **Inputs/Parameters**: 60 ms more for each picture
- **Step-by-Step Procedure**:
  1. Compare driven time with playing time.
- **Expected Result**: Difference under 0.15 s.
- **Automation Status**: Automated, `tests/test_logging.py::test_table_and_video_agree_on_a_slow_computer` (markers: hardware, integration)

### TC-LOG-008: Wheel and speed of each used frame equal the command the simulator got

- **Test ID**: TC-LOG-008
- **Title**: Wheel and speed of each used frame equal the command the simulator got
- **Category**: 7. Logging accuracy and integrity
- **Priority**: Critical
- **Objective**: Compare the table with the commands sent.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Take the frames that led to a command, from `timing.csv`.
  2. Compare with what the simulator received.
- **Expected Result**: All equal, in the same order.
- **Automation Status**: Automated, `tests/test_logging.py::test_table_has_the_commands_that_were_sent` (markers: integration)

### TC-LOG-009: Replaying the sent commands at the same times leads to the same state

- **Test ID**: TC-LOG-009
- **Title**: Replaying the sent commands at the same times leads to the same state
- **Category**: 7. Logging accuracy and integrity
- **Priority**: High
- **Objective**: Compare sent commands with the final state.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Give the noted commands to a new simulator.
  2. Advance it to the same frame times.
  3. Compare the end states.
- **Expected Result**: Equal in every bit.
- **Automation Status**: Automated, `tests/test_logging.py::test_sent_commands_explain_the_final_position` (markers: integration)

### TC-LOG-010: The counts in summary.txt equal the rows of the tables

- **Test ID**: TC-LOG-010
- **Title**: The counts in summary.txt equal the rows of the tables
- **Category**: 7. Logging accuracy and integrity
- **Priority**: Medium
- **Objective**: Compare the summary with the tables.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Compare frames, processed frames, turns and departures.
- **Expected Result**: All equal, and no error.
- **Automation Status**: Automated, `tests/test_logging.py::test_summary_agrees_with_the_tables` (markers: integration)

### TC-LOG-011: The camera video is called original.mp4, as README.md says

- **Test ID**: TC-LOG-011
- **Title**: The camera video is called original.mp4, as README.md says
- **Category**: 7. Logging accuracy and integrity
- **Priority**: Low
- **Objective**: Check the file name. The assignment asks for the original video, without a name.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. List the videos.
- **Expected Result**: `original.mp4` and `overlay.mp4`.
- **Automation Status**: Automated, `tests/test_logging.py::test_video_has_the_required_name` (markers: integration)

### TC-LOG-012: A JSON file records board, frame rate, speeds and seed of the run

- **Test ID**: TC-LOG-012
- **Title**: A JSON file records board, frame rate, speeds and seed of the run
- **Category**: 7. Logging accuracy and integrity
- **Priority**: Medium
- **Objective**: Check for metadata of the run.
- **Preconditions**: One 2.5 s run of `simulate --board 2 --no-window` in a temporary folder.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Look for a JSON file.
- **Expected Result**: It exists, with the right mode, board, time, speeds, frame rate and seed.
- **Automation Status**: Automated, `tests/test_logging.py::test_run_saves_metadata` (markers: integration)

### TC-LOG-013: --no-window saves the run with an OpenCV that has no windows

- **Test ID**: TC-LOG-013
- **Title**: --no-window saves the run with an OpenCV that has no windows
- **Category**: 7. Logging accuracy and integrity
- **Priority**: High
- **Objective**: Check a computer without window support.
- **Preconditions**: `cv2.destroyAllWindows` raises an error, as in `opencv-python-headless`.
- **Inputs/Parameters**: 0.5 s with `--no-window`
- **Step-by-Step Procedure**:
  1. Run.
  2. List the files.
- **Expected Result**: `frames.csv` is saved.
- **Automation Status**: Automated, `tests/test_logging.py::test_files_are_saved_without_gui_support` (markers: integration)

## 8. Edge cases: reproducibility

### TC-REP-001: Two runs with the same seed and commands are equal in every bit

- **Test ID**: TC-REP-001
- **Title**: Two runs with the same seed and commands are equal in every bit
- **Category**: 8. Edge cases: reproducibility
- **Priority**: Critical
- **Objective**: Show that a simulation can be repeated.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 30 random commands, seed 5
- **Step-by-Step Procedure**:
  1. Run twice.
  2. Compare states and pictures.
- **Expected Result**: Equal in every bit.
- **Automation Status**: Automated, `tests/test_edge_cases.py::test_same_commands_give_the_same_drive` (markers: unit)

### TC-REP-002: With a controlled clock, detection, control and saved files repeat exactly

- **Test ID**: TC-REP-002
- **Title**: With a controlled clock, detection, control and saved files repeat exactly
- **Category**: 8. Edge cases: reproducibility
- **Priority**: High
- **Objective**: The same for the whole loop and its files.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 45 frames
- **Step-by-Step Procedure**:
  1. Run twice with recorder and table.
  2. Compare the files.
- **Expected Result**: `frames.csv` and `original.mp4` equal in every byte.
- **Automation Status**: Automated, `tests/test_edge_cases.py::test_same_drive_gives_the_same_files` (markers: integration)

### TC-REP-003: Two runs of simulate --fixed-step with equal options save equal commands

- **Test ID**: TC-REP-003
- **Title**: Two runs of simulate --fixed-step with equal options save equal commands
- **Category**: 8. Edge cases: reproducibility
- **Priority**: Medium
- **Objective**: The same for the program as a user starts it.
- **Preconditions**: The simulated clock of `--fixed-step`. The normal mode follows the real clock.
- **Inputs/Parameters**: `simulate --fixed-step` twice, 1.5 s
- **Step-by-Step Procedure**:
  1. Compare wheel and speed of the first 40 rows.
- **Expected Result**: No difference.
- **Automation Status**: Automated, `tests/test_edge_cases.py::test_simulate_mode_repeats_itself` (markers: integration)

## 8. Edge cases: fail-safe stop

### TC-SAFE-001: When the video stops, the program sends a stop within 0.4 s

- **Test ID**: TC-SAFE-001
- **Title**: When the video stops, the program sends a stop within 0.4 s
- **Category**: 8. Edge cases: fail-safe stop
- **Priority**: Critical
- **Objective**: Check the watchdog of the program.
- **Preconditions**: Real clock, full pipeline.
- **Inputs/Parameters**: 25 frames, then none for 1.2 s
- **Step-by-Step Procedure**:
  1. Drive.
  2. Let the video stop.
  3. Look at the commands.
- **Expected Result**: Only stops, from 0.4 s after the last frame was taken.
- **Automation Status**: Automated, `tests/test_edge_cases.py::test_program_stops_the_car_without_new_frames` (markers: integration)

### TC-SAFE-002: Without new commands the simulated car keeps its last one. A known limit

- **Test ID**: TC-SAFE-002
- **Title**: Without new commands the simulated car keeps its last one. A known limit
- **Category**: 8. Edge cases: fail-safe stop
- **Priority**: High
- **Objective**: Write down that the simulated car has no watchdog. What the real car does is not measured (`race-day.md`), so the simulator must not claim a safe stop. The program stops the car itself, see TC-SAFE-001.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: One command: steering 50, speed 20
- **Step-by-Step Procedure**:
  1. Send it once.
  2. Wait 2 s.
- **Expected Result**: Still about 33 cm/s.
- **Automation Status**: Automated, `tests/test_edge_cases.py::test_simulated_car_has_no_watchdog` (markers: unit)

### TC-SAFE-003: A stop after a flood of 1000 Hz acts after the link delay, and not later

- **Test ID**: TC-SAFE-003
- **Title**: A stop after a flood of 1000 Hz acts after the link delay, and not later
- **Category**: 8. Edge cases: fail-safe stop
- **Priority**: Critical
- **Objective**: Check a stop behind a full queue.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 1000 commands per second for 1 s, extra delay of 0 and 500 ms
- **Step-by-Step Procedure**:
  1. Flood.
  2. Call `stop()`.
  3. Wait for the delay and three braking times.
- **Expected Result**: Under 6 percent of full speed.
- **Automation Status**: Automated, `tests/test_edge_cases.py::test_stop_after_a_flood` (markers: stress)

### TC-SAFE-004: After an emergency stop, commands of another sender do not drive the car

- **Test ID**: TC-SAFE-004
- **Title**: After an emergency stop, commands of another sender do not drive the car
- **Category**: 8. Edge cases: fail-safe stop
- **Priority**: Medium
- **Objective**: Check a stop while another sender goes on.
- **Preconditions**: Board 4 is loaded, and the test controls the clock.
- **Inputs/Parameters**: 1000 commands per second for 2 s, `stop()` after 1 s
- **Step-by-Step Procedure**:
  1. Flood.
  2. Stop in the middle.
- **Expected Result**: Speed under 1 cm/s at the end.
- **Automation Status**: Automated, `tests/test_edge_cases.py::test_stop_wins_against_an_active_flood` (markers: stress)

## 8. Edge cases: documents

### TC-DOC-001: docs/STD.md and the tests list the same test cases at the same paths

- **Test ID**: TC-DOC-001
- **Title**: docs/STD.md and the tests list the same test cases at the same paths
- **Category**: 8. Edge cases: documents
- **Priority**: Medium
- **Objective**: Keep this document and the tests in step.
- **Preconditions**: None
- **Inputs/Parameters**: `docs/STD.md` and `tests/test_*.py`
- **Step-by-Step Procedure**:
  1. Collect the numbers and paths of both.
  2. Compare them.
- **Expected Result**: The same list, each number once.
- **Automation Status**: Automated, `tests/test_edge_cases.py::test_every_test_case_has_one_test` (markers: unit)

## 9. Video replay

### TC-VID-001: Uploading a video shows its progress and gives an overlay and a table

- **Test ID**: TC-VID-001
- **Title**: Uploading a video shows its progress and gives an overlay and a table
- **Category**: 9. Video replay
- **Priority**: Critical
- **Objective**: Check the whole way of the upload button.
- **Preconditions**: A video of ten frames. The file dialog is replaced, and the window stays hidden.
- **Inputs/Parameters**: Names `drive.mp4`, `my drive 1.mp4` and a Hebrew name
- **Step-by-Step Procedure**:
  1. Press the upload button.
  2. Wait until the button is free again.
  3. Count the frames of the overlay.
- **Expected Result**: One overlay with all ten frames, one CSV file, and the window shows the result.
- **Automation Status**: Automated, `tests/test_replay_window.py::test_uploaded_video_is_processed_and_saved` (markers: integration)

### TC-VID-002: A file that is no usable video is reported and leaves no folder

- **Test ID**: TC-VID-002
- **Title**: A file that is no usable video is reported and leaves no folder
- **Category**: 9. Video replay
- **Priority**: High
- **Objective**: Check wrong input.
- **Preconditions**: None
- **Inputs/Parameters**: A missing file, a text file, an empty file, a square video
- **Step-by-Step Procedure**:
  1. Process the file.
  2. Look for a run folder.
  3. Delete the file.
- **Expected Result**: A clear error, no folder in `output/`, and the file is not locked.
- **Automation Status**: Automated, `tests/test_replay_window.py::test_unusable_file_is_reported_and_leaves_no_folder` (markers: integration)

### TC-VID-003: A failure is shown in the window, and the next video still works

- **Test ID**: TC-VID-003
- **Title**: A failure is shown in the window, and the next video still works
- **Category**: 9. Video replay
- **Priority**: High
- **Objective**: Show that an error does not end the window.
- **Preconditions**: The processing is replaced.
- **Inputs/Parameters**: A video that fails, then a good one
- **Step-by-Step Procedure**:
  1. Start the first video.
  2. Read the text.
  3. Start the second one.
- **Expected Result**: The reason is shown, the result buttons stay locked, and the second video works.
- **Automation Status**: Automated, `tests/test_replay_window.py::test_failure_is_shown_and_another_video_can_follow` (markers: unit)

### TC-VID-004: No second video can start while one is processed

- **Test ID**: TC-VID-004
- **Title**: No second video can start while one is processed
- **Category**: 9. Video replay
- **Priority**: Medium
- **Objective**: Check that results cannot mix.
- **Preconditions**: The processing is replaced and waits in the middle.
- **Inputs/Parameters**: One video, held at 50 percent
- **Step-by-Step Procedure**:
  1. Start.
  2. Read the state of the buttons.
  3. Let it finish.
- **Expected Result**: All buttons are locked, the bar shows 50 percent, and after that the result is shown.
- **Automation Status**: Automated, `tests/test_replay_window.py::test_buttons_are_locked_while_a_video_is_processed` (markers: unit)

### TC-VID-005: Closing the window stops the work after the current frame

- **Test ID**: TC-VID-005
- **Title**: Closing the window stops the work after the current frame
- **Category**: 9. Video replay
- **Priority**: High
- **Objective**: Check the end in the middle of a video.
- **Preconditions**: The processing is replaced and never ends by itself.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Start a video.
  2. Close the window.
- **Expected Result**: The worker has ended and the window is gone.
- **Automation Status**: Automated, `tests/test_replay_window.py::test_closing_the_window_stops_the_work` (markers: unit)

### TC-VID-006: A cancelled video leaves an overlay that plays up to that frame

- **Test ID**: TC-VID-006
- **Title**: A cancelled video leaves an overlay that plays up to that frame
- **Category**: 9. Video replay
- **Priority**: Medium
- **Objective**: Show that files are closed properly.
- **Preconditions**: A video of ten frames.
- **Inputs/Parameters**: Cancelled after frame 4
- **Step-by-Step Procedure**:
  1. Process the video and cancel.
  2. Count the frames of the overlay.
- **Expected Result**: The overlay plays and has 4 frames.
- **Automation Status**: Automated, `tests/test_replay_window.py::test_cancelling_leaves_a_playable_part` (markers: integration)

## 10. Seeing virtual objects

### TC-SEE-001: A drawn light is found at its true place, 20 to 45 cm ahead

- **Test ID**: TC-SEE-001
- **Title**: A drawn light is found at its true place, 20 to 45 cm ahead
- **Category**: 10. Seeing virtual objects
- **Priority**: Critical
- **Objective**: Show that the distance of a light is right.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: Pairs of lights 20, 30 and 45 cm ahead
- **Step-by-Step Procedure**:
  1. Draw a pair.
  2. Detect.
  3. Compare with the true places of the poles.
- **Expected Result**: Two lights, each at most 1.5 cm from its pole.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_light_is_found_at_its_true_place` (markers: integration)

### TC-SEE-002: A drawn crosswalk is found at its true middle

- **Test ID**: TC-SEE-002
- **Title**: A drawn crosswalk is found at its true middle
- **Category**: 10. Seeing virtual objects
- **Priority**: High
- **Objective**: Show that a crosswalk is found at its place.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: Crosswalks 20 to 35 cm ahead
- **Step-by-Step Procedure**:
  1. Draw a crosswalk.
  2. Detect.
- **Expected Result**: One crosswalk with its middle at most 1.5 cm from the true one.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_crosswalk_is_found_at_its_true_place` (markers: integration)

### TC-SEE-003: People on both sides are found where their feet touch the ground

- **Test ID**: TC-SEE-003
- **Title**: People on both sides are found where their feet touch the ground
- **Category**: 10. Seeing virtual objects
- **Priority**: Critical
- **Objective**: Show that people are found where they stand.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: One person on each side, 20, 30 and 45 cm ahead
- **Step-by-Step Procedure**:
  1. Draw the crosswalk with its people.
  2. Detect.
- **Expected Result**: Two people, each at most 1.5 cm from the true feet.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_people_are_found_where_their_feet_are` (markers: integration)

### TC-SEE-004: Every color of a light is read correctly, on both lights of a pair

- **Test ID**: TC-SEE-004
- **Title**: Every color of a light is read correctly, on both lights of a pair
- **Category**: 10. Seeing virtual objects
- **Priority**: Critical
- **Objective**: Show that every color of a light is read.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: Green, yellow, red, red and yellow, off; 20, 30 and 45 cm
- **Step-by-Step Procedure**:
  1. Draw a pair in the color.
  2. Detect.
- **Expected Result**: Both lights have that color.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_every_color_is_read` (markers: integration)

### TC-SEE-005: A light seen from the opposite lane is not a light

- **Test ID**: TC-SEE-005
- **Title**: A light seen from the opposite lane is not a light
- **Category**: 10. Seeing virtual objects
- **Priority**: High
- **Objective**: Show that a light of the opposite lane is ignored.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: A car that drives against the lane toward a light
- **Step-by-Step Procedure**:
  1. Draw the back of the pair.
  2. Detect.
- **Expected Result**: No light.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_back_of_a_light_gives_nothing` (markers: integration)

### TC-SEE-006: The direction of a turned light is measured with about the right value

- **Test ID**: TC-SEE-006
- **Title**: The direction of a turned light is measured with about the right value
- **Category**: 10. Seeing virtual objects
- **Priority**: High
- **Objective**: Show that the direction of a turned light is measured.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: Lights turned 20 to 60 degrees against the car
- **Step-by-Step Procedure**:
  1. Draw each fully visible turned light.
  2. Compare the measured heading with the true one.
- **Expected Result**: At least 10 samples, median error at most 15 degrees.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_turned_light_gives_its_heading` (markers: integration)

### TC-SEE-007: A light behind a person has the right color or none, never a wrong one

- **Test ID**: TC-SEE-007
- **Title**: A light behind a person has the right color or none, never a wrong one
- **Category**: 10. Seeing virtual objects
- **Priority**: Critical
- **Objective**: Show that a covered lamp never gives a wrong color.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: A person at many places between the camera and a light, four colors
- **Step-by-Step Procedure**:
  1. Draw the light and the person.
  2. Detect.
- **Expected Result**: The right color, no color or no light. At least one case is covered.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_covered_lamp_never_gives_a_wrong_color` (markers: integration)

### TC-SEE-008: A colored spot of the wrong size is not an object

- **Test ID**: TC-SEE-008
- **Title**: A colored spot of the wrong size is not an object
- **Category**: 10. Seeing virtual objects
- **Priority**: Medium
- **Objective**: Show that colored spots are not taken for objects.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: Blue, magenta and turquoise rectangles of wrong sizes
- **Step-by-Step Procedure**:
  1. Paint a spot into a picture.
  2. Detect.
- **Expected Result**: Nothing is found.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_spot_of_the_wrong_size_is_no_object` (markers: unit)

### TC-SEE-009: Drawing works on a copy of the picture

- **Test ID**: TC-SEE-009
- **Title**: Drawing works on a copy of the picture
- **Category**: 10. Seeing virtual objects
- **Priority**: Medium
- **Objective**: Show that drawing does not change the camera picture.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: A pair of lights and a crosswalk with four people
- **Step-by-Step Procedure**:
  1. Draw the objects.
  2. Compare the original with its copy.
- **Expected Result**: The original is unchanged, the result differs.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_drawing_leaves_the_original_picture` (markers: unit)

### TC-SEE-010: Objects behind the car are not drawn

- **Test ID**: TC-SEE-010
- **Title**: Objects behind the car are not drawn
- **Category**: 10. Seeing virtual objects
- **Priority**: Medium
- **Objective**: Show that nothing behind the car is drawn.
- **Preconditions**: Simulated camera pictures on the boards `white` and `5` (pink), objects drawn with `ar_view.draw_objects`.
- **Inputs/Parameters**: A pair of lights, or a crosswalk with people, 30 cm behind
- **Step-by-Step Procedure**:
  1. Draw the object.
- **Expected Result**: The picture is unchanged.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_nothing_is_drawn_behind_the_car` (markers: unit)

### TC-SEE-011: Nothing lasting is found in the videos of the three races

- **Test ID**: TC-SEE-011
- **Title**: Nothing lasting is found in the videos of the three races
- **Category**: 10. Seeing virtual objects
- **Priority**: Critical
- **Objective**: No false alarms on the real camera.
- **Preconditions**: The three `races/*/original.mp4`.
- **Inputs/Parameters**: Every frame
- **Step-by-Step Procedure**:
  1. Detect in each frame.
  2. Count frames in a row for each kind.
- **Expected Result**: No kind is found in 3 frames in a row.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_no_lasting_object_in_a_real_race` (markers: integration)

### TC-SEE-012: Nothing lasting is found in a simulated lap without objects

- **Test ID**: TC-SEE-012
- **Title**: Nothing lasting is found in a simulated lap without objects
- **Category**: 10. Seeing virtual objects
- **Priority**: Critical
- **Objective**: No false alarms in the simulator.
- **Preconditions**: All six boards without objects.
- **Inputs/Parameters**: A car every 1.1 cm along the lane
- **Step-by-Step Procedure**:
  1. Render each place.
  2. Detect.
  3. Count frames in a row.
- **Expected Result**: No kind is found in 3 frames in a row.
- **Automation Status**: Automated, `tests/test_object_detection.py::test_no_lasting_object_in_a_simulated_lap` (markers: integration)

## 11. Map window

### TC-MAP-001: The six tool buttons are icons without text, each with a tooltip

- **Test ID**: TC-MAP-001
- **Title**: The six tool buttons are icons without text, each with a tooltip
- **Category**: 11. Map window
- **Priority**: Medium
- **Objective**: Show that the tools are icons only.
- **Preconditions**: Board `5`, a standing car. The window stays hidden, and mouse events are simulated.
- **Inputs/Parameters**: None
- **Step-by-Step Procedure**:
  1. Open the window.
  2. Look at the six tool buttons.
- **Expected Result**: Each has an icon, no text and a tooltip.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_tool_buttons_have_icons_without_text` (markers: unit)

### TC-MAP-002: A light offers left, both and right, and both is the default

- **Test ID**: TC-MAP-002
- **Title**: A light offers left, both and right, and both is the default
- **Category**: 11. Map window
- **Priority**: High
- **Objective**: Show the choice of the sides.
- **Preconditions**: Board `5`, a standing car. The window stays hidden, and mouse events are simulated.
- **Inputs/Parameters**: Both light tools
- **Step-by-Step Procedure**:
  1. Choose a light.
  2. Press each side.
- **Expected Result**: Left, both and right are offered; both is the default.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_light_offers_three_sides_with_both_chosen` (markers: unit)

### TC-MAP-003: The 8 splits and the mirror button give all 14 cases

- **Test ID**: TC-MAP-003
- **Title**: The 8 splits and the mirror button give all 14 cases
- **Category**: 11. Map window
- **Priority**: High
- **Objective**: Show that every case of pedestrians can be chosen.
- **Preconditions**: Board `5`, a standing car. The window stays hidden, and mouse events are simulated.
- **Inputs/Parameters**: 1 to 4 people
- **Step-by-Step Procedure**:
  1. Choose each count and split.
  2. Press the mirror button and repeat.
- **Expected Result**: 8 splits are offered, with the mirror 14 cases.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_eight_splits_and_the_mirror_give_all_fourteen_cases` (markers: unit)

### TC-MAP-004: A click places the object and puts the ghost away

- **Test ID**: TC-MAP-004
- **Title**: A click places the object and puts the ghost away
- **Category**: 11. Map window
- **Priority**: Critical
- **Objective**: Check placing with the mouse.
- **Preconditions**: Board `5`, a standing car. The window stays hidden, and mouse events are simulated.
- **Inputs/Parameters**: Both lights and the crosswalk
- **Step-by-Step Procedure**:
  1. Choose a tool.
  2. Click on the lane.
- **Expected Result**: One object is added and the ghost is put away.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_click_places_and_puts_the_ghost_away` (markers: unit)

### TC-MAP-005: A refused click keeps the ghost and adds nothing

- **Test ID**: TC-MAP-005
- **Title**: A refused click keeps the ghost and adds nothing
- **Category**: 11. Map window
- **Priority**: High
- **Objective**: Check a refused place.
- **Preconditions**: A light stands on the map.
- **Inputs/Parameters**: A click 20 cm from it
- **Step-by-Step Procedure**:
  1. Choose a light.
  2. Click.
- **Expected Result**: Nothing is added and the ghost stays.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_refused_click_keeps_the_ghost_and_adds_nothing` (markers: unit)

### TC-MAP-006: The ghost is green, orange or red, with an eye for a hidden light

- **Test ID**: TC-MAP-006
- **Title**: The ghost is green, orange or red, with an eye for a hidden light
- **Category**: 11. Map window
- **Priority**: High
- **Objective**: Check the colors of the ghost.
- **Preconditions**: Board `5`, a standing car. The window stays hidden, and mouse events are simulated.
- **Inputs/Parameters**: Allowed, late, hidden and refused places
- **Step-by-Step Procedure**:
  1. Choose a light.
  2. Move the mouse to the place.
- **Expected Result**: Green, orange or red; an eye only for a hidden light.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_ghost_shows_whether_the_place_is_allowed` (markers: unit)

### TC-MAP-007: The forbidden parts show only while a light is placed or dragged

- **Test ID**: TC-MAP-007
- **Title**: The forbidden parts show only while a light is placed or dragged
- **Category**: 11. Map window
- **Priority**: High
- **Objective**: Check when the forbidden parts show.
- **Preconditions**: Two lights stand on the map.
- **Inputs/Parameters**: Tools and a drag
- **Step-by-Step Procedure**:
  1. Draw the map with no tool, a crosswalk, a light and a drag.
- **Expected Result**: Red parts only for a light that is placed or dragged; the dragged one has none.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_forbidden_parts_only_while_a_light_is_placed_or_dragged` (markers: unit)

### TC-MAP-008: Dragging moves an object and puts it back to its start state

- **Test ID**: TC-MAP-008
- **Title**: Dragging moves an object and puts it back to its start state
- **Category**: 11. Map window
- **Priority**: High
- **Objective**: Check dragging.
- **Preconditions**: A light that turned yellow.
- **Inputs/Parameters**: A drag to a free place
- **Step-by-Step Procedure**:
  1. Drag the light.
- **Expected Result**: It moves and is in its start state.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_dragging_moves_the_object_and_starts_it_again` (markers: unit)

### TC-MAP-009: A short press on an object opens its menu and does not move it

- **Test ID**: TC-MAP-009
- **Title**: A short press on an object opens its menu and does not move it
- **Category**: 11. Map window
- **Priority**: Medium
- **Objective**: Check the menu of an object.
- **Preconditions**: A light stands on the map.
- **Inputs/Parameters**: A press with 0 or 3 pixels of movement
- **Step-by-Step Procedure**:
  1. Press and release.
- **Expected Result**: The menu opens and nothing moves.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_short_press_opens_the_menu` (markers: unit)

### TC-MAP-010: The trash deletes one object, and a double click does no harm

- **Test ID**: TC-MAP-010
- **Title**: The trash deletes one object, and a double click does no harm
- **Category**: 11. Map window
- **Priority**: High
- **Objective**: Check deleting from the menu.
- **Preconditions**: Two lights stand on the map.
- **Inputs/Parameters**: A double click on the trash
- **Step-by-Step Procedure**:
  1. Open the menu.
  2. Press the trash twice.
  3. Click where the light was.
- **Expected Result**: Only that light is deleted, once, without an error.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_trash_deletes_and_a_double_click_is_harmless` (markers: unit)

### TC-MAP-011: An object may disappear while it is dragged or its menu is open

- **Test ID**: TC-MAP-011
- **Title**: An object may disappear while it is dragged or its menu is open
- **Category**: 11. Map window
- **Priority**: High
- **Objective**: Show that the window survives an object that disappears.
- **Preconditions**: A light that is dragged, or whose menu is open.
- **Inputs/Parameters**: Delete it from the world
- **Step-by-Step Procedure**:
  1. Draw the map.
  2. Release the mouse.
- **Expected Result**: The drag and the menu end without an error.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_object_that_disappears_while_it_is_held` (markers: unit)

### TC-MAP-012: A key, the stop button and closing the window each stop the run once

- **Test ID**: TC-MAP-012
- **Title**: A key, the stop button and closing the window each stop the run once
- **Category**: 11. Map window
- **Priority**: Critical
- **Objective**: Check every way of ending the run.
- **Preconditions**: Board `5`, a standing car. The window stays hidden, and mouse events are simulated.
- **Inputs/Parameters**: A key, the stop button, closing the window
- **Step-by-Step Procedure**:
  1. Stop in one way.
  2. Stop again.
- **Expected Result**: `on_stop` is called exactly once.
- **Automation Status**: Automated, `tests/test_ar_window.py::test_every_way_of_stopping_calls_on_stop_once` (markers: unit)

## 12. Virtual world and driving

### TC-AR-001: Two lights are at least 40 cm apart, on both sides and across the lap start

- **Test ID**: TC-AR-001
- **Title**: Two lights are at least 40 cm apart, on both sides and across the lap start
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Show the distance rule at its exact limit.
- **Preconditions**: Board `white` without pictures. The test moves the car and the clock.
- **Inputs/Parameters**: 39.9 and 40 cm behind, before and across the start of the lap, with the second light on the left, right or both sides
- **Step-by-Step Procedure**:
  1. Place the first light.
  2. Place the second one.
- **Expected Result**: 39.9 cm is refused and changes nothing. 40 cm is allowed.
- **Automation Status**: Automated, `tests/test_virtual_world.py::test_two_lights_need_a_distance` (markers: unit)

### TC-AR-002: Dragging a light into a forbidden part changes nothing, elsewhere it restarts

- **Test ID**: TC-AR-002
- **Title**: Dragging a light into a forbidden part changes nothing, elsewhere it restarts
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Show that dragging obeys the same rule.
- **Preconditions**: Board `white` without pictures. The test moves the car and the clock.
- **Inputs/Parameters**: Two lights, the second one moved to 39.9 cm and to 50 cm from the first
- **Step-by-Step Procedure**:
  1. Let the second light begin its sequence.
  2. Move it to both places.
- **Expected Result**: The refused move changes nothing. The allowed one puts the light back to its start state.
- **Automation Status**: Automated, `tests/test_virtual_world.py::test_dragging_follows_the_same_rule` (markers: unit)

### TC-AR-003: A light that starts green turns yellow, red, red and yellow, and green

- **Test ID**: TC-AR-003
- **Title**: A light that starts green turns yellow, red, red and yellow, and green
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Check the sequence and its times.
- **Preconditions**: Board `white` without pictures. The test moves the car and the clock.
- **Inputs/Parameters**: 5 random seeds
- **Step-by-Step Procedure**:
  1. Wait 3 s without a car that sees the light.
  2. Report it as seen.
  3. Note every color and its time.
- **Expected Result**: Green until it is seen, then 0.1 to 0.5 s, yellow 1 s, red 2 s, red and yellow 1 s, green.
- **Automation Status**: Automated, `tests/test_virtual_world.py::test_green_light_changes_after_the_car_has_seen_it` (markers: unit)

### TC-AR-004: A light that starts red waits until the car stands up to 10 cm before its line

- **Test ID**: TC-AR-004
- **Title**: A light that starts red waits until the car stands up to 10 cm before its line
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Check that a red light changes for a car that stops a little before the line.
- **Preconditions**: Board `white` without pictures. The test moves the car and the clock.
- **Inputs/Parameters**: The car stands 0, 5 and 9.8 cm before the line
- **Step-by-Step Procedure**:
  1. Drive there and stop.
  2. Note every color and its time.
- **Expected Result**: Red for 2 s after the car stands, red and yellow 1 s, green.
- **Automation Status**: Automated, `tests/test_virtual_world.py::test_red_light_changes_after_the_car_stands` (markers: unit)

### TC-AR-005: A light disappears when the rear has passed it, and its place is free again

- **Test ID**: TC-AR-005
- **Title**: A light disappears when the rear has passed it, and its place is free again
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check when a light goes away.
- **Preconditions**: Board `white` without pictures. The test moves the car and the clock.
- **Inputs/Parameters**: A light on the left, the right and both sides
- **Step-by-Step Procedure**:
  1. Drive until only the front has passed.
  2. Drive on by 2 cm.
  3. Place a new light there.
- **Expected Result**: The light stays until the rear has passed it. Then its place is free.
- **Automation Status**: Automated, `tests/test_virtual_world.py::test_light_disappears_behind_the_rear_of_the_car` (markers: unit)

### TC-AR-006: A stuck light keeps its color, also behind the car, until it is repaired

- **Test ID**: TC-AR-006
- **Title**: A stuck light keeps its color, also behind the car, until it is repaired
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check the four stuck states and the repair.
- **Preconditions**: Board `white` without pictures. The test moves the car and the clock.
- **Inputs/Parameters**: Stuck on green, yellow and red, switched off, for both kinds of light
- **Step-by-Step Procedure**:
  1. Break the light and wait 5 s.
  2. Repair it.
  3. Break it again and drive past it.
- **Expected Result**: The color does not change. After the repair the light ends with green. Behind the car it stays, is marked, and can be deleted.
- **Automation Status**: Automated, `tests/test_virtual_world.py::test_stuck_light_stays_until_it_is_repaired` (markers: unit)

### TC-AR-007: Deleting removes one object only, a pair and a crosswalk with people as a whole

- **Test ID**: TC-AR-007
- **Title**: Deleting removes one object only, a pair and a crosswalk with people as a whole
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check that nothing else changes.
- **Preconditions**: Board `white` without pictures. The test moves the car and the clock.
- **Inputs/Parameters**: A pair, a crosswalk with four people, another light
- **Step-by-Step Procedure**:
  1. Delete the crosswalk twice.
  2. Delete the pair and place a new one at once.
  3. Delete all.
- **Expected Result**: Each time only the chosen object is gone. The second click does nothing.
- **Automation Status**: Automated, `tests/test_virtual_world.py::test_deleting_changes_no_other_object` (markers: unit)

### TC-AR-008: In all 14 cases people wait until they are seen, cross, and disappear at once

- **Test ID**: TC-AR-008
- **Title**: In all 14 cases people wait until they are seen, cross, and disappear at once
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Check order, times and places of the people.
- **Preconditions**: Board `white` without pictures. The test moves the car and the clock.
- **Inputs/Parameters**: All 14 ways to divide 1 to 4 people, together and one by one
- **Step-by-Step Procedure**:
  1. Report only the crosswalk as seen.
  2. Report the people.
  3. Follow them until the road is free.
- **Expected Result**: Nobody walks before he is seen. Whoever waits stands at the edge, and whoever arrives is gone at once. One by one only one walks at a time.
- **Automation Status**: Automated, `tests/test_virtual_world.py::test_people_cross_the_road` (markers: unit)

### TC-AR-009: The car stops for red, yellow, red and yellow, and a light that is off

- **Test ID**: TC-AR-009
- **Title**: The car stops for red, yellow, red and yellow, and a light that is off
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Check the table of the rules for lights.
- **Preconditions**: A straight lane. The test tells the rules what the car sees.
- **Inputs/Parameters**: All five colors, with the line where the car has to brake now
- **Step-by-Step Procedure**:
  1. Show the light in three frames.
- **Expected Result**: The car stops for all but green.
- **Automation Status**: Automated, `tests/test_traffic_rules.py::test_color_decides_at_the_line` (markers: unit)

### TC-AR-010: Someone on or beside a crosswalk stops the car, also too late. An empty one not

- **Test ID**: TC-AR-010
- **Title**: Someone on or beside a crosswalk stops the car, also too late. An empty one not
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Check that people always stop the car.
- **Preconditions**: A straight lane. The test tells the rules what the car sees.
- **Inputs/Parameters**: Nobody, someone on the crosswalk, beside it, on both sides; in time, too late, and with the line behind the car
- **Step-by-Step Procedure**:
  1. Show the crosswalk in three frames.
- **Expected Result**: Somebody always stops the car. An empty crosswalk never does.
- **Automation Status**: Automated, `tests/test_traffic_rules.py::test_people_always_stop_the_car` (markers: unit)

### TC-AR-011: An object counts after 3 frames in a row and is gone after 5 without it

- **Test ID**: TC-AR-011
- **Title**: An object counts after 3 frames in a row and is gone after 5 without it
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check that single wrong frames do not matter.
- **Preconditions**: A straight lane. The test tells the rules what the car sees.
- **Inputs/Parameters**: A red light in front of a standing car
- **Step-by-Step Procedure**:
  1. Show the light in 4 frames.
  2. Show nothing in 6 frames.
- **Expected Result**: It counts from the third frame on, and is gone at the fifth empty one.
- **Automation Status**: Automated, `tests/test_traffic_rules.py::test_object_counts_after_three_frames_and_is_gone_after_five` (markers: unit)

### TC-AR-012: After 10 s at a light that does not change the car reports it and stays

- **Test ID**: TC-AR-012
- **Title**: After 10 s at a light that does not change the car reports it and stays
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check the report of a broken light.
- **Preconditions**: A straight lane. The test tells the rules what the car sees.
- **Inputs/Parameters**: A light that stays red for 20 s, then red and yellow, then green
- **Step-by-Step Procedure**:
  1. Wait 9.8 s.
  2. Wait 10 s more.
  3. Change the color.
- **Expected Result**: One report after 10 s. The car stays, and drives at green.
- **Automation Status**: Automated, `tests/test_traffic_rules.py::test_unchanged_light_is_reported_once` (markers: unit)

### TC-AR-013: No module that sees or decides imports the virtual world, also not indirectly

- **Test ID**: TC-AR-013
- **Title**: No module that sees or decides imports the virtual world, also not indirectly
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Show that the car cannot know the virtual world.
- **Preconditions**: The source files
- **Inputs/Parameters**: Detection, object detection, traffic rules, controller, planner, local map and camera motion
- **Step-by-Step Procedure**:
  1. Follow all imports, also indirect ones.
- **Expected Result**: None reaches the virtual world, its picture, its window or the simulator.
- **Automation Status**: Automated, `tests/test_traffic_rules.py::test_seeing_and_deciding_never_import_the_virtual_world` (markers: unit)

### TC-AR-014: The car stops before the line from 15 cm on, and follows the rules below that

- **Test ID**: TC-AR-014
- **Title**: The car stops before the line from 15 cm on, and follows the rules below that
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Measure how close an object may appear.
- **Preconditions**: Closed loop with a controlled clock: simulator, drawing, detection, controller.
- **Inputs/Parameters**: A light and a person with the stop line 5, 10, 15, 20 and 30 cm ahead of the moving car, and a light 5 cm ahead. 5 runs each, shifted within one frame.
- **Step-by-Step Procedure**:
  1. Drive at normal speed.
  2. Place the object between two frames.
  3. Note stop, distance and time.
- **Expected Result**: From 15 cm on the car stops before the line. Below that it stops for people, and passes a light or stops before its line. The table is saved in `output/ar_too_close.csv`.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_object_appears_close_to_the_car` (markers: integration)

### TC-AR-015: The car stops for a red light, for people and for a light that turns red

- **Test ID**: TC-AR-015
- **Title**: The car stops for a red light, for people and for a light that turns red
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Check a whole drive.
- **Preconditions**: Closed loop with a controlled clock: simulator, drawing, detection, controller.
- **Inputs/Parameters**: Board `white` with a red light, three people and a green light
- **Step-by-Step Procedure**:
  1. Drive until everything has disappeared.
- **Expected Result**: Three stops, each 0 to 10 cm before its line. No wheel leaves the lane, and every object is seen, passed and gone.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_drive_past_two_lights_and_people` (markers: integration)

### TC-AR-016: The car stops close enough to a red light in a turn that the light changes

- **Test ID**: TC-AR-016
- **Title**: The car stops close enough to a red light in a turn that the light changes
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check the distance to a light behind a bend.
- **Preconditions**: Closed loop with a controlled clock: simulator, drawing, detection, controller.
- **Inputs/Parameters**: Seven places in turns on all six boards
- **Step-by-Step Procedure**:
  1. Drive toward a red light in a turn.
- **Expected Result**: The car stands at most 10 cm before and 2 cm behind the line, and the light changes.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_light_in_a_turn` (markers: integration)

### TC-AR-017: In all 14 cases, together and one by one, the car waits until the road is free

- **Test ID**: TC-AR-017
- **Title**: In all 14 cases, together and one by one, the car waits until the road is free
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Check that the car never starts too early.
- **Preconditions**: Closed loop with a controlled clock: simulator, drawing, detection, controller. People walk faster, to make the test shorter.
- **Inputs/Parameters**: All 14 cases, together and one by one
- **Step-by-Step Procedure**:
  1. Let the people appear in front of the car.
  2. Follow the speed of the car until the crosswalk is gone.
- **Expected Result**: The car stands as long as somebody walks or waits, and drives on after that.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_car_never_starts_while_somebody_is_there` (markers: integration)

### TC-AR-018: The car drives on if its light or its crosswalk is deleted, also while braking

- **Test ID**: TC-AR-018
- **Title**: The car drives on if its light or its crosswalk is deleted, also while braking
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check deleting at any moment.
- **Preconditions**: Closed loop with a controlled clock: simulator, drawing, detection, controller.
- **Inputs/Parameters**: A light and a crosswalk with people, deleted while the car brakes and while it waits
- **Step-by-Step Procedure**:
  1. Delete the object.
- **Expected Result**: After 1.5 s the car drives at normal speed again.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_car_drives_on_after_deleting` (markers: integration)

### TC-AR-019: The car reports a light that does not change, and stays until it is repaired

- **Test ID**: TC-AR-019
- **Title**: The car reports a light that does not change, and stays until it is repaired
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check a broken light in the closed loop.
- **Preconditions**: Closed loop with a controlled clock: simulator, drawing, detection, controller. The report comes after 2 s here.
- **Inputs/Parameters**: Stuck on red, stuck on yellow, switched off; repaired and deleted
- **Step-by-Step Procedure**:
  1. Wait 5 s in front of the light.
  2. Repair or delete it.
- **Expected Result**: One report, and the car stays. After the repair it waits for green. After deleting it drives at once.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_car_waits_at_a_broken_light` (markers: integration)

### TC-AR-020: After 30 s at a red light the car drives on inside its lane

- **Test ID**: TC-AR-020
- **Title**: After 30 s at a red light the car drives on inside its lane
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Check that the car does not forget the lane.
- **Preconditions**: Closed loop with a controlled clock: simulator, drawing, detection, controller.
- **Inputs/Parameters**: A red light for 32 s on a straight of `white` and in a turn of board 5
- **Step-by-Step Procedure**:
  1. Wait.
  2. Delete the light and drive 3.5 s.
- **Expected Result**: On the straight no wheel leaves the lane, in the narrow turn at most two.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_long_wait_does_not_lose_the_lane` (markers: integration)

### TC-AR-021: An object that is in the world but not in the picture changes nothing

- **Test ID**: TC-AR-021
- **Title**: An object that is in the world but not in the picture changes nothing
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Show that only the picture matters.
- **Preconditions**: Closed loop with a controlled clock: simulator, drawing, detection, controller. The drawing is switched off.
- **Inputs/Parameters**: A light and four people in the world
- **Step-by-Step Procedure**:
  1. Drive 3 s.
  2. Drive the same way without objects.
- **Expected Result**: Both drives are equal, and nothing is detected.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_object_that_is_not_drawn_causes_no_reaction` (markers: integration)

### TC-AR-022: A run of the mode ar saves the usual files, ar.mp4 and events.csv

- **Test ID**: TC-AR-022
- **Title**: A run of the mode ar saves the usual files, ar.mp4 and events.csv
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check the files of a run.
- **Preconditions**: The real pipeline with its threads. A function takes the place of the window.
- **Inputs/Parameters**: One light, about 4 s
- **Step-by-Step Procedure**:
  1. Run the mode `ar`.
  2. Read the files.
- **Expected Result**: All files exist, `ar.mp4` has every processed frame, and `events.csv` has the placed light.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_ar_mode_saves_its_files` (markers: integration)

### TC-AR-023: Where the map shows no warning, the car does not pass a light that is still green

- **Test ID**: TC-AR-023
- **Title**: Where the map shows no warning, the car does not pass a light that is still green
- **Category**: 12. Virtual world and driving
- **Priority**: High
- **Objective**: Check that the warning triangle covers every place where a green light changes too late.
- **Preconditions**: Closed loop with a controlled clock. The light stays green for the longest possible time.
- **Inputs/Parameters**: Five places without a warning on the boards `white` and `5`
- **Step-by-Step Procedure**:
  1. Place a light that starts green.
  2. Drive toward it from 90 cm away.
- **Expected Result**: The light turns red before the car has passed it.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_green_light_without_a_warning_changes_in_time` (markers: integration)

### TC-AR-024: In a turn, where a side of the road is hidden, the car waits, but not too long

- **Test ID**: TC-AR-024
- **Title**: In a turn, where a side of the road is hidden, the car waits, but not too long
- **Category**: 12. Virtual world and driving
- **Priority**: Critical
- **Objective**: Check people who walk out of the picture at its side.
- **Preconditions**: Closed loop with a controlled clock. The car stands at an angle to the crosswalk.
- **Inputs/Parameters**: Three people one by one, at two places in turns of `white` and one of board 5
- **Step-by-Step Procedure**:
  1. Drive toward the crosswalk.
  2. Follow the speed of the car until the crosswalk is gone.
- **Expected Result**: The car stands as long as somebody is there, and drives on less than 3.5 s after the last one.
- **Automation Status**: Automated, `tests/test_ar_drive.py::test_people_in_a_turn` (markers: integration)

## 13. Place of the real car

### TC-LOC-001: The place is right within 2 cm, also after a click that was some cm wrong

- **Test ID**: TC-LOC-001
- **Title**: The place is right within 2 cm, also after a click that was some cm wrong
- **Category**: 13. Place of the real car
- **Priority**: Critical
- **Objective**: Compare the calculated place with the true one.
- **Preconditions**: The simulated car plays the real one. The program sees its pictures after the video delay.
- **Inputs/Parameters**: Boards `white`, `printed`, `5` and `2`, clicks 2 to 4 cm beside the true start
- **Step-by-Step Procedure**:
  1. Click.
  2. Drive 5 s.
  3. Compare the places after 2 s.
- **Expected Result**: Never more than 2 cm away, with a median below 0.6 cm.
- **Automation Status**: Automated, `tests/test_localizer.py::test_place_is_right_while_the_car_drives` (markers: integration)

### TC-LOC-002: Without a click on the map the car waits and asks for it

- **Test ID**: TC-LOC-002
- **Title**: Without a click on the map the car waits and asks for it
- **Category**: 13. Place of the real car
- **Priority**: Critical
- **Objective**: Show that the car does not start by itself.
- **Preconditions**: The simulated car plays the real one. The program sees its pictures after the video delay.
- **Inputs/Parameters**: No click for one second, then one at the right place
- **Step-by-Step Procedure**:
  1. Wait.
  2. Click.
  3. Drive 1 s.
- **Expected Result**: The car stands in the state `WAIT` and the program asks for the place. After the click it drives.
- **Automation Status**: Automated, `tests/test_localizer.py::test_car_does_not_drive_before_its_place_is_known` (markers: integration)

### TC-LOC-003: After a click at a wrong place the car stops at the next turn at the latest

- **Test ID**: TC-LOC-003
- **Title**: After a click at a wrong place the car stops at the next turn at the latest
- **Category**: 13. Place of the real car
- **Priority**: Critical
- **Objective**: Show that a wrong click ends in a stop.
- **Preconditions**: The simulated car plays the real one. The program sees its pictures after the video delay.
- **Inputs/Parameters**: A click at another side of the board
- **Step-by-Step Procedure**:
  1. Click.
  2. Drive up to 4 s and wait.
  3. Click at the right place.
- **Expected Result**: The car stands and asks again. After the right click it drives.
- **Automation Status**: Automated, `tests/test_localizer.py::test_car_stops_if_it_is_somewhere_else` (markers: integration)

### TC-LOC-004: With the calculated place the car obeys objects as with the true one

- **Test ID**: TC-LOC-004
- **Title**: With the calculated place the car obeys objects as with the true one
- **Category**: 13. Place of the real car
- **Priority**: High
- **Objective**: Check the whole chain with a calculated place.
- **Preconditions**: The simulated car plays the real one. The program sees its pictures after the video delay.
- **Inputs/Parameters**: A red light and two people
- **Step-by-Step Procedure**:
  1. Place both.
  2. Drive until they are gone.
- **Expected Result**: One stop at each, 2 cm behind to 10 cm before the line.
- **Automation Status**: Automated, `tests/test_localizer.py::test_located_car_obeys_a_light_and_people` (markers: integration)

### TC-LOC-005: In the races of the real car the laps are right, and fixed objects stay in place

- **Test ID**: TC-LOC-005
- **Title**: In the races of the real car the laps are right, and fixed objects stay in place
- **Category**: 13. Place of the real car
- **Priority**: Critical
- **Objective**: Check the place with pictures of the real car.
- **Preconditions**: The three recorded races with their commands and times
- **Inputs/Parameters**: Eight fixed places around each board
- **Step-by-Step Procedure**:
  1. Follow the car through the whole race.
  2. Count its laps.
  3. Compare the lines around each fixed place with the lines in the picture.
- **Expected Result**: 6, 5 and 5 full laps, as on the videos of the phone. Less than 5 percent unsure pictures. The lines are off by less than 1 cm in the median.
- **Automation Status**: Automated, `tests/test_localizer.py::test_place_in_the_recorded_races` (markers: integration)

### TC-LOC-006: While the place is unsure the car stands, and no object disappears silently

- **Test ID**: TC-LOC-006
- **Title**: While the place is unsure the car stands, and no object disappears silently
- **Category**: 13. Place of the real car
- **Priority**: Critical
- **Objective**: Show that an unsure place is safe.
- **Preconditions**: The simulated car plays the real one. The program sees its pictures after the video delay. The limit of the spread is set to 0 for some time.
- **Inputs/Parameters**: An empty crosswalk ahead
- **Step-by-Step Procedure**:
  1. Make the place unsure.
  2. Wait 3 s.
  3. Allow the place again.
  4. Click.
- **Expected Result**: The car stands, the crosswalk is still drawn, and after 2 s only a click helps. The events are logged.
- **Automation Status**: Automated, `tests/test_located_car.py::test_unsure_place_stops_the_car_and_keeps_the_objects` (markers: integration)

### TC-LOC-007: drive --ar works on the video of a race, finds the car and sends nothing

- **Test ID**: TC-LOC-007
- **Title**: drive --ar works on the video of a race, finds the car and sends nothing
- **Category**: 13. Place of the real car
- **Priority**: Critical
- **Objective**: Check the command line with a recording.
- **Preconditions**: The video of race 2. A function takes the place of the window.
- **Inputs/Parameters**: `drive --ar --board white --video ...`
- **Step-by-Step Procedure**:
  1. Show the start.
  2. Follow the car for 6 s.
  3. Place a light and end the run.
- **Expected Result**: The car on the map drives, all files are saved, and nothing is sent.
- **Automation Status**: Automated, `tests/test_located_car.py::test_drive_with_objects_on_a_recorded_race` (markers: integration)

### TC-LOC-008: A car that is put back elsewhere does not steer by lines from its old place

- **Test ID**: TC-LOC-008
- **Title**: A car that is put back elsewhere does not steer by lines from its old place
- **Category**: 13. Place of the real car
- **Priority**: Critical
- **Objective**: Show that a car that is put elsewhere forgets the old lines.
- **Preconditions**: The simulated car plays the real one. The program sees its pictures after the video delay.
- **Inputs/Parameters**: From the upper straight to another part of board 5
- **Step-by-Step Procedure**:
  1. Let the car see its first place.
  2. Move it by hand.
  3. Click at the new place.
- **Expected Result**: It drives, with at most two wheels outside the lane.
- **Automation Status**: Automated, `tests/test_located_car.py::test_car_that_was_moved_by_hand_forgets_its_old_lines` (markers: integration)
