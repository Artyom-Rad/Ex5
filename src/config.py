"""All settings of the project.

A value marked TEMPORARY was not measured on the real car. It is a placeholder
that lets the simulator run, and has to be replaced after a measurement.
Lengths are in centimeters, times in seconds and angles in degrees.
"""

from pathlib import Path

# --- Track (Race Ex4.docx, "Track info") -------------------------------------
BOARD_LENGTH = 100.0
BOARD_WIDTH = 70.0
LINE_WIDTH = 0.5

# --- Car (Race Ex4.docx, "Car specs") ----------------------------------------
CAR_LENGTH = 6.8
CAR_BODY_WIDTH = 3.0
WHEELBASE = 4.0
FRONT_TRACK_WIDTH = 3.0
REAR_TRACK_WIDTH = 3.2

# Measured: (speed command, real speed in cm per second), on a straight. The real speed does
# not grow evenly with the command. 20 comes from a drive on board #1 that was filmed from
# above. The last three were timed over 1 m. 60 is only the mean of two turns with the old
# steering bytes, so on a straight it is faster.
# 15 comes from two more filmed drives. The motor almost stalls there, and in turns the
# car fell to 10 to 15 cm per second. So 15 is no speed to race with.
# The camera corrects these values while driving, see camera_motion.py.
REAL_SPEEDS = ((0.0, 0.0), (15.0, 17.0), (20.0, 33.0), (60.0, 73.0), (95.3, 90.0),
               (98.4, 94.0), (100.0, 95.0))
# Measured with full steering: (real speed, radius to the middle of the car). Exact to
# about 0.5 cm at speed 20 and 1 cm at speed 60.
# Turns get wider at higher speed. To the right at 70 cm per second the radius grew from
# 13 to 17, and the last value is used.
# TEMPORARY: the second value of each side was measured with the old bytes 0x40 and 0xC0.
TURNING_RADII_LEFT = ((26.0, 16.0), (76.0, 22.5))
TURNING_RADII_RIGHT = ((21.0, 11.5), (70.0, 17.0))
# From the same drive: full steering slows the car from 33 to 31.6 cm per second in a left
# turn, and to 30 in a right turn. In full circles it was slower (26 and 21), but the turns of
# the boards are too short for that.
FULL_TURN_SPEED_LEFT = 0.96
FULL_TURN_SPEED_RIGHT = 0.91
# Time to close 63% of a speed difference. Filmed from above, twice each start, one stop.
SPEED_UP_TIME = 0.33
SLOW_DOWN_TIME = 0.07
# Measured with latency-test. The sum is exact to about 0.01, see SCREEN_DELAY for the parts.
COMMAND_DELAY = 0.035       # from sending a command until the wheels have turned half way
VIDEO_DELAY = 0.125         # from taking a frame to receiving it, 0.11 to 0.16

# --- Commands ----------------------------------------------------------------
STEERING_CENTER = 50.0
STEERING_MIN = 0.0
STEERING_MAX = 100.0
DEGREES_PER_STEERING_UNIT = 45.0 / 25.0  # 25 units on the scale are 45 degrees
SPEED_STOP = 0.0
SPEED_MAX = 100.0

# --- Camera ------------------------------------------------------------------
# Measured from a picture of an A4 sheet, taken by the camera of the car.
CAMERA_HEIGHT = 3.0           # height of the lens center
CAMERA_PITCH = 2.5            # positive is tilted upward
CAMERA_FIELD_OF_VIEW = 110.0  # horizontal
# In the middle of a picture of FRAME_WIDTH. The horizon is 12.5 rows below the middle, and
# the tilt is 2.5 degrees. Toward the sides a degree gets more pixels.
CAMERA_PIXELS_PER_DEGREE = 5.0
CAMERA_FORWARD = 3.0          # TEMPORARY, from the rear axle to the lens
FRAME_WIDTH = 640
FRAME_HEIGHT = 360
FRAME_RATE = 30.0           # as reported by the camera of the car
FRAME_RATE_ERROR_MAX = 0.05  # a simulator video that is farther off gets its true rate

# --- Simulated picture -------------------------------------------------------
# Colors and noise were chosen by eye from the pictures and videos.
BOARD_PIXELS_PER_CM = 20
CAMERA_SUPERSAMPLING = 2    # draw larger and shrink, so far lines stay smooth
VIEW_DISTANCE = 200.0       # ground farther than this is drawn as wall
BOARD_COLORS = {"white": (225, 225, 225), "pink": (180, 150, 235)}  # BGR
LINE_COLOR = (30, 30, 30)
START_LINE_COLOR = (120, 50, 50)
START_LINE_WIDTH = 0.7     # the hand-drawn chequered strip on board 1
FLOOR_COLOR = (105, 110, 115)
WALL_COLOR = (170, 185, 190)
ROOM_DISTANCE = 250.0       # from the middle of the board to the walls
ROOM_BOX_COUNT = 150        # furniture and pictures on the walls
ROOM_CONTRAST = 35.0        # standard deviation of their colors, in gray levels
ROOM_PICTURE_PIXELS_PER_DEGREE = 6.0  # a little more than CAMERA_PIXELS_PER_DEGREE
IMAGE_NOISE = 3.0           # TEMPORARY, standard deviation, in gray levels
NOISE_SEED = 1
SIMULATION_STEP = 0.01

# --- Timing ------------------------------------------------------------------
COMMAND_REPEAT_RATE = 20.0  # per second, as in beginner_car_control.py
FRESHNESS_WINDOW = 0.3      # VIDEO_DELAY, the p99 of vision and command, and 0.05 more
THREAD_STOP_TIMEOUT = 15.0  # longer than STOP_TIMEOUT and the video timeout
DECISION_TIME = 0.01        # from starting a decision to sending it, see summary.txt
WARM_UP_FRAMES = 15         # calculated before a drive, because the first ones are slow
WAIT_TIMEOUT = 0.1          # how often a waiting thread checks if it must stop

# --- Line detection ----------------------------------------------------------
# Frames are shrunk to this size before detection.
DETECTION_WIDTH = 320
DETECTION_HEIGHT = 180
# The frame is turned into a view of the ground from above, in this area.
# Distances are from the rear axle, forward and to each side. Steering uses the
# near part. The far part is for the red dot, which announces the next turn.
GROUND_VIEW_NEAR = 4.0
GROUND_VIEW_FAR = 45.0
GROUND_VIEW_SIDE = 22.0
GROUND_PIXELS_PER_CM = 4

# Color rules. A pixel belongs to a line if it is darker than this part of the
# board around it, whatever the board color is.
LINE_DARKNESS = 0.7
LINE_SURROUNDINGS = 1.6     # width of the area that is compared, in cm
# The surroundings must be about as bright as the board, so that dark gaps in the
# floor are not lines. Most of the view is board, so a high percentile of the
# brightness is a typical board pixel and not a dark floor.
BOARD_BRIGHTNESS = 0.5
BOARD_PERCENTILE = 70
# A pixel is blue ink, and not a line, if it keeps this much more of the blue light
# of the board than of the red. On the black lines in videos 7, 8 and 17 the 99th
# percentile is 0.11. In warm light the start line of board 1 needs a value below 0.15.
BLUE_INK = 0.13

# Shape rules, in cm. Wider than the written sizes, because pictures are blurred.
DASH_LENGTH_MIN = 0.5
DASH_LENGTH_MAX = 8.0
DASH_WIDTH_MAX = 1.7
BORDER_LENGTH_MIN = 5.0     # shorter pieces that are no dashes are dirt

# Far away a border gets thin and breaks into short pieces that look like dashes. On
# board 5 such a piece twice bent the line the wrong way. A piece that continues the end
# of a border like this is no dash.
BORDER_GAP_MAX = 4.5        # from the end of the border to the piece, in cm
BORDER_PIECE_MAX = 2.0      # longer pieces are kept as dashes
BORDER_PIECE_ANGLE = 25.0   # largest change of direction, in degrees
BORDER_END_LENGTH = 5.0     # the direction of the end is measured over these cm
BORDER_END_SKIPPED = 1.5    # without the nearest ones, because the line is wide
BORDER_END_ONE_SIDED = 0.8  # 1 at a true end, near 0 in the middle of a border

# Rules for joining dashes to a chain. A cost is a gap in cm that grows with the
# change of direction, so a gap to the side has to be smaller.
DASH_COST_MAX = 5.5         # between two dashes
SECOND_DASH_COST_MAX = 8.0  # the same, while the direction of the line is only a guess
CHAIN_ANGLE_MAX = 55.0      # largest change of direction between two dashes
FIRST_DASH_COST_MAX = 16.0  # from the front of the car to the first dash
FIRST_ANGLE_MAX = 100.0     # while the direction of the line is not known yet
CROSSWISE_LENGTH = 1.3      # a longer piece must lie along the driving direction,
CROSSWISE_ANGLE = 60.0      # up to this angle

# A line that begins farther away than this is not reached yet. Until then the car
# drives between the borders, or it would cut the corner on the way to the line.
REACHED_DISTANCE = 15.0

# Rules for choosing between chains, in cm of cost.
DASH_SCORE = 3.0            # what each dash of a chain is worth
SCORED_DASHES_MAX = 4       # more dashes than this do not make a chain better
SIDEWAYS_PENALTY = 4.0      # for a chain that starts at a right angle to the car
CROSSWISE_PENALTY = 10.0    # for a chain that starts with a crosswise piece

BORDER_SEARCH_FAR = 14.0    # borders are searched up to this far beside the line
WALK_STEP = 1.5             # step along the lane when only borders are visible
TYPICAL_LANE_WIDTH = 12.0   # TEMPORARY, used when only one border line is visible
LOOK_AHEAD_LIMIT = 25.0     # up to here a dash may be used for steering

# --- Local map ----------------------------------------------------------------
MAP_MEMORY = 1.8            # how long a line is remembered after it was seen
# The car in a recorded video does not follow our commands, so the estimated speed is often
# wrong there, and older lines would be put in the wrong place.
RECORDED_VIDEO_MEMORY = 0.0
MAP_POINT_STEP = 3          # every third border pixel is enough
MAP_JOIN_DISTANCE = 2.5     # new points that end closer to the old line continue on it
MAP_REST_ANGLE = 60.0       # but not if it turns away from them by more than this
MAP_REST_POINTS = 4         # directions are measured over this many points of a line
MAP_LINE_POINTS_MIN = 4     # a shorter line (one point for each cm) has no direction
MAP_LINE_BEHIND = 25        # cm of the line that are kept behind the car
MAP_BEND_LENGTH = 9         # the bend at the end of the line is measured over these cm
MAP_BEND_RADIUS_MIN = 9.0   # the line is not continued with a tighter bend
# A dash that is really a piece of a border, or lies behind one, is not a dash of our lane.
# Only borders that were seen from close by can tell this. Far away, dashes run together.
MAP_SURE_DISTANCE = 18.0    # from the car to the border, when it was seen
MAP_DASH_TO_BORDER = 1.2    # a true dash is never closer to a border than this, in cm
MAP_BORDER_GAP_MAX = 6.0    # a piece up to this far behind the end of a border can continue it,
MAP_BORDER_SIDE_MAX = 1.5   # and it lies up to this far beside the straight way on
MAP_DASHES_COMPARED = 200   # so many dashes tell how long the dashes of this board are
MAP_DASHES_MIN = 20         # with fewer the length is not known yet
MAP_LEARN_STEP = 2.0        # cm that the car drives before it measures dashes again
MAP_DASH_TOO_LONG = 1.25    # a piece longer than the long dashes by this factor is a border
MAP_ROW_DASHES = 3          # so many dashes in a row are our line, also behind one border
MAP_ROW_SHORTEST = 0.5      # if none is shorter than this share of the usual length
MAP_CAR_TO_BORDER = 2.5     # from the middle of a car that is surely in the lane, in cm
MAP_CROSSING_DISTANCE = 0.7  # a way that comes closer to a border than this crosses it
# Dashes with a border on both sides, this far from each other, look like our lane.
LANE_WIDTHS = (8.0, 16.0)
MAP_LANE_REACH = 14.0       # farther from the line than this, the lane is not known
MAP_CONTINUATION = 20       # cm that are added to the end of the line
# The continuation is an arc. Many are tried, and the one that stays between the
# remembered borders and is most like the end of the line is used.
MAP_ARC_BENDS = 15          # from the tightest left to the tightest right bend
MAP_ARC_TURN = 0.5          # a single dash is drawn at an odd angle, by up to this, radians
MAP_ARC_TURNS = 5
MAP_ARC_CLEARANCE = 5.0     # closer to a border than this costs, in cm
MAP_ARC_BEND_WEIGHT = 40.0  # for another bend than the line had, (radians per cm) squared
MAP_ARC_TURN_WEIGHT = 2.0   # for another direction at its beginning, radians squared
MAP_ARC_VIEW = 45           # borders in this area around the end of the line are used, in cm
MAP_ARC_PIXELS_PER_CM = 2

# --- Planner ------------------------------------------------------------------
# Tuned in the simulator on boards 1, 2 and 4.
PLAN_PARTS = 5              # steering choices in one drive, so 3 ** 5 drives are compared
PLAN_DISTANCE = 44.0        # length of a drive. With the measured speeds 36 was too short.
PLAN_TIME_MAX = 1.6
PLAN_SPEED_MIN = 8.0        # keeps the drives of a very slow car short, cm per second
PLAN_STEP = 0.04
PLAN_VIEW_SIDE = 50         # the borders are looked up in this area to each side
PLAN_PIXELS_PER_CM = 3
PLAN_CLEARANCE = 2.5        # a wheel that is closer to a border than this costs
PLAN_CROSSING_DISTANCE = 0.25  # a wheel that is closer than this is on the border
PLAN_CROSSING_COST = 6.0    # for each cm with a wheel on a border
PLAN_LINE_STEP = 3          # every third step is compared with the line
PLAN_OFFSET_WEIGHT = 0.015  # for the distance from the line, squared
PLAN_OFFSET_FREE = 4.5      # farther from the line than this costs much more,
PLAN_FAR_OFF_FACTOR = 20.0  # by this factor, so that the car stays in its own lane
PLAN_HEADING_WEIGHT = 1.5   # for ending in another direction than the line, radians squared
PLAN_PROGRESS_WEIGHT = 0.06  # for each cm along the line
PLAN_TURN_FRAMES = 3        # a turn that lasted so many frames ends only if two frames want it
PLAN_CHANGE_WEIGHT = 0.25   # for changing the steering, against shaking

# --- Speed --------------------------------------------------------------------
# The real car never gets more than SPEED_LIMIT. Raise it only after a clean lap.
SPEED_LIMIT = 20.0
# Tuned in the simulator with the measured car.
STRAIGHT_SPEED = 20.0       # faster gives no more laps, because the car speeds up slowly
TURN_SPEED = 20.0           # default, the operator can change it for each run
TURN_ANGLE = 25.0           # the line ahead bends more than this in a turn, degrees
STRAIGHT_FRAMES_MIN = 3     # frames in a row that must look straight before speeding up
BRAKING_DISTANCE = 35.0     # slow down when a frame shows a turn closer than this

# --- Motion measured from the camera ------------------------------------------
# The part of the room that is compared between two frames, in degrees from straight
# ahead and from the horizon.
ROOM_VIEW_SIDE = 48.0
ROOM_VIEW_TOP = 29.0
ROOM_VIEW_BOTTOM = 2.0
ROOM_PIXELS_PER_DEGREE = 2.5  # about as in a frame of DETECTION_WIDTH
ROOM_BLUR_FINE = 0.75       # smaller details than this are noise, in pixels
ROOM_BLUR_COARSE = 6.0      # larger ones than this are light and shadow
ROOM_WEAK_FREQUENCY = 0.01  # part of the mean strength of the frequencies
ROOM_RESPONSE_MIN = 0.3     # 1 is a perfect match
TURN_RATE_MAX = 400.0       # a faster turn is a wrong match, degrees per second
MOTION_TIME_MIN = 0.12      # the speed is measured over about this time
MOTION_TIME_MAX = 0.4       # after more time too few of the lines are still visible
MOTION_DISTANCE_MAX = 11.0  # largest distance that is tried, in cm
MOTION_DISTANCE_STEP = 0.25
MOTION_POINT_STEP = 2       # every second line pixel is enough
MOTION_POINTS_MIN = 25
MOTION_VIEW_NEAR = 9.0      # lines are compared in this area, in cm,
MOTION_VIEW_FAR = 28.0
MOTION_VIEW_SLOPE = 1.2     # which gets wider by this much with the distance
MOTION_VIEW_MARGIN = 10.0
MOTION_ERROR_MAX = 1.5      # a point farther from every line than this has no match, in cm
MOTION_COST_MAX = 0.45      # a worse mean error than this is no match, in cm
MOTION_RANGE_RESERVE = 1.0  # the expected distance must be this far inside the range
MOTION_ERROR_CHANGE_MIN = 0.7  # a point whose error changes less than this tells nothing
MOTION_CONTRAST_MIN = 0.25  # how much better the best distance must fit than the others
MOTION_SURPRISE_COST = 0.04  # for each cm away from the expected distance

# --- Estimated motion ---------------------------------------------------------
MOTION_STEP = 0.02          # the estimate is calculated in steps of this time
MOTION_HISTORY_LENGTH = 100  # steps of this time or longer, so at least 2 seconds
SPEED_GAIN = 0.2            # part of a measured speed error that is corrected at once
# A measured speed is wrong if it is outside this range of the estimated speed and also of
# the speed measured before. Dashes look alike, so sometimes the wrong ones are matched.
SPEED_JUMP_RANGE = (0.5, 1.6)
SPEED_JUMPS_MAX = 6         # after this many similar ones in a row it is true
SPEED_FACTOR_GAIN = 0.05    # part that is remembered as a faster or slower car
SPEED_FACTOR_MIN = 0.4
SPEED_FACTOR_MAX = 1.6
SPEED_FACTOR_FROM = 8.0     # cm per second, a slower car is only starting or stopping

# --- Turns and laps, found from the estimated motion --------------------------
TURN_WINDOW = 8.0           # the direction is compared over this distance, in cm. A wide
                            # turn is driven in short pieces, and 6 lost some of them.
TURN_WINDOW_DEGREES = 15.0  # a larger change over the window is a turn
TURN_DEGREES_MIN = 30.0     # smaller turns are only corrections
LAP_DEGREES = 300.0         # a lap is 360, with room for errors of the estimate

# --- Lost line ----------------------------------------------------------------
# Tested in the simulator in the half turn of board 2, at turn speed 20.
TURNING_WINDOW = 0.25       # the car is turning if its direction changed in this time
TURNING_DEGREES = 12.0      # by more than this. A full turn gives 20 to 30 degrees.
FINISH_TURN_TIME = 1.0      # longest time to finish a turn without the dashed line
SURE_FRAMES = 3             # frames in a row that must agree if the car is in the lane or not
OUTSIDE_TIME_MAX = 1.5      # longest time to drive back to the lane before giving up
BLIND_TURN_TIME = 0.5       # longest time to drive on without any line

# --- Link to the real car -----------------------------------------------------
# The values come from beginner_car_control.py. Driving forward and steering were tested
# on our car, an RCFPV model 6401.
CAR_ADDRESS = "172.16.11.1"
CONTROL_PORT = 23458
STREAM_ADDRESS = "rtsp://172.16.11.1/live/ch00_1"
BASE_PACKET = bytes.fromhex("ca 47 d5 00 00 00 00 00 66 80 80 80 00 00 80 99")
STEERING_OFFSET = 9
THROTTLE_OFFSET = 10
CHECKSUM_OFFSET = 14
CHECKSUM_INPUT_OFFSETS = (9, 10, 11)  # combined with XOR
CENTER_BYTE = 0x80
# Found with steering-test on the real car: beyond them the wheels do not turn further.
STEERING_BYTE_LEFT = 0x38
STEERING_BYTE_RIGHT = 0xC8
STOP_BYTE = 0x80
FORWARD_BYTE = 0xFF         # speed 100. Speed 20 is 0x99, and 60 is 0xCC.
BACKWARD_BYTE = 0x76        # manual driving only

FRAME_RATE_RANGE = (5.0, 120.0)  # a stream may report a rate that is nonsense
STREAM_TIMEOUT_MS = 3000    # waiting longer than this means that the stream is lost
STOP_REPEATS = 10
STOP_INTERVAL = 0.05
STOP_TIMEOUT = 10.0         # how long to try to stop the car without a network
MANUAL_STEERING_STEP = 4
MANUAL_THROTTLE_STEP = 2    # change of the forward byte for each + or - key
RECORDING_WIDTH_MAX = 1280  # larger frames are shrunk, because writing them is slow

# --- Latency test ---------------------------------------------------------------
FLASH_COUNT = 30            # how often the screen changes between black and white
FLASH_PAUSE = 0.8           # shortest time between two changes, longer than any delay
FLASH_CONTRAST_MIN = 25.0   # gray levels. A smaller change is not the screen.
# TEMPORARY, from the program to the light of the screen. An error here makes VIDEO_DELAY
# too small and COMMAND_DELAY too large by the same time, so their sum stays correct.
SCREEN_DELAY = 0.03

# --- Virtual objects ------------------------------------------------------------
# Mode `ar` draws traffic lights, crosswalks and pedestrians into the camera picture. The car
# knows their sizes and colors, as a driver does, but never their places. In cm.
LIGHT_BESIDE_BORDER = 2.0   # from the border line to the pole
LIGHT_HEIGHT = 11.5
LIGHT_HEAD_HEIGHT = 5.5     # the upper part, with the three lamps
LIGHT_HEAD_WIDTH = 4.0
LIGHT_POLE_WIDTH = 0.8      # still more than 3 pixels from 60 cm away
LAMP_HEIGHTS = (10.4, 8.75, 7.1)  # middles of the red, the yellow and the green lamp
LAMP_RADIUS = 0.7
PERSON_HEIGHT = 5.5         # lower than the lamps, so that people rarely hide them
PERSON_WIDTH = 1.4
PERSON_BESIDE_BORDER = 1.2  # where people wait
PERSON_SPEED = 6.0          # cm per second, so that a lane takes about 2.5 seconds
CROSSWALK_DEPTH = 6.0       # along the lane
STRIPE_WIDTH = 1.2          # also the gap between two stripes
STRIPE_INSET = 1.0          # from the border line to the first stripe
STOP_LINE_WIDTH = 0.6
LIGHT_STOP_DISTANCE = 15.0  # from the stop line to the light. Closer, its top leaves the picture.
CROSSWALK_STOP_DISTANCE = 5.0  # from the stop line to the crosswalk, so both sides are visible

# Colors in BGR. In the pictures of the three races these three strong colors almost never
# appear, and they are far from white and pink.
LIGHT_HEAD_COLOR = (230, 30, 10)      # blue
PERSON_COLOR = (225, 10, 190)         # magenta
STRIPE_COLOR = (170, 190, 0)          # turquoise
LIGHT_BACK_COLOR = (95, 95, 95)       # gray, it says nothing to the opposite lane
STOP_LINE_COLOR = (0, 70, 230)        # orange red, only for the person who watches
LAMP_COLORS = ((0, 0, 255), (0, 255, 255), (0, 255, 0))  # red, yellow and green
LAMP_OFF_COLOR = (35, 35, 35)

# Rules of the virtual world. Times are in seconds.
LIGHT_GAP_MIN = 40.0        # along the track between two lights, in cm
LIGHT_SEEN_FROM = 30.0      # a light that is hidden from here may be seen too late, in cm
LIGHT_FACE_MIN = 0.35       # visible share of the width. A light from the side is not readable.
GROUP_SNAP = 5.0            # a crosswalk this close to its place at a light moves there, in cm
GREEN_AFTER_SEEN = (0.1, 0.5)  # random. In one second the car would be past the light.
# From a picture until the car has decided by what it shows, with the three frames that it needs
# to believe it. Measured in live runs on an old laptop, in the simulator and with a race video.
SEEING_TIME = 0.33
LOCATED_SEEING_TIME = 0.46  # for the real car, whose place has to be found too
YELLOW_TIME = 1.0
RED_TIME = 2.0
RED_YELLOW_TIME = 1.0
STANDING_SPEED = 1.0        # a slower car stands, in cm per second,
STANDING_TIME = 0.3         # if it does so for this time
STANDING_DISTANCE = 10.0    # a red light waits for a car this close to its stop line, in cm
DISAPPEAR_AFTER = 5.0       # for the option to disappear some time after the car saw it
LANE_SAMPLE_STEP = 0.5      # the borders are measured at every such place, in cm
LANE_DIRECTION_LENGTH = 6.0  # the direction of the hand-drawn lane is a mean over these cm
AR_SEED = 1
AR_VIEW_DISTANCE = 100.0    # objects farther than this from the camera are not drawn, in cm
AR_SCENES_KEPT = 60         # 2 seconds of pictures, more than any delay

# --- Seeing virtual objects -------------------------------------------------------
# (lowest, highest) hue, saturation and brightness, as OpenCV counts them. Hue ends at 180.
LIGHT_HEAD_RANGE = ((112, 180, 120), (128, 255, 255))
PERSON_RANGE = ((140, 180, 120), (156, 255, 255))
STRIPE_RANGE = ((82, 180, 100), (98, 255, 255))
LAMP_BRIGHTNESS_MIN = 150   # of a lamp that is on, and also its saturation
LAMP_HUE_ERROR = 12         # the hues of red, yellow and green are 30 apart
LIGHT_DISTANCE_MAX = 70.0   # farther poles are too thin, in cm from the lens
PERSON_DISTANCE_MAX = 50.0  # a little farther than crosswalks. People walk when they are seen, and
                            # would have crossed long before the car arrives.
OBJECT_HEIGHT_ERROR = 0.2   # allowed difference from the height that belongs to the distance
OBJECT_PIXELS_ERROR = 3.0   # and this many pixels more
OBJECT_PIXELS_MIN = 12      # smaller spots are noise
STRIPE_VIEW_FAR = 45.0      # crosswalks are searched up to here, in cm
STRIPE_CELLS_PER_CM = 3     # fine enough to join two stripes, but not two crosswalks
CROSSWALK_NEAREST = 9.0     # closer to the rear axle its near end may be below the picture, in cm
STRIPE_AREA_MIN = 8.0       # square cm of color, less is no crosswalk
LIGHT_TURN_MAX = 72         # a light turned farther away than this is not readable, in degrees
LIGHT_TURN_STEP = 4         # between the directions that are compared
OBJECT_FRAMES_MIN = 3       # an object counts after so many frames in a row,
OBJECT_FRAMES_LOST = 5      # and is gone after so many frames in a row without it
OBJECT_MOVE_MAX = 6.0       # between two frames an object cannot move farther, in cm
OBJECT_PICTURE_MARGIN = 6   # closer to the edge of the picture it may be cut, in pixels

# --- Traffic rules ------------------------------------------------------------------
TRAFFIC_STOP_RESERVE = 3.5  # the car stops about this far before the line, in cm. One frame is
                            # 1.1, and the rest is for the error of the distance.
TRAFFIC_GO_CLOSER = 6.0     # a car that stands farther before the line goes on, in cm. Behind a
                            # bend it can find out only then that it has stopped too early.
TRAFFIC_NEAR_LINE = 4.0     # the middle of our lane is this close to the known line, in cm
TRAFFIC_STOP_ERROR = 0.5    # with less room than this the car does not try to stop any more
TRAFFIC_ROAD_HALF = 5.0     # closer to the line than this is on the road in any case
TRAFFIC_PAIR_WIDTHS = (8.0, 28.0)  # between the two lights of a pair, in cm
TRAFFIC_PAIR_ERROR = 0.4    # one may seem to stand so much ahead of the other, for each cm aside
TRAFFIC_BEND_MAX = 80.0     # a light that needs a sharper bend belongs to another lane, in degrees
TRAFFIC_TURN_MIN = 25.0     # a light that is turned more than this against the known line stands
                            # behind a bend that the car does not see yet, in degrees
TRAFFIC_HEADING_GAIN = 0.3  # how much a new frame changes the measured direction of a light
TRAFFIC_WAITING_REACH = 4.5  # whoever waits for a crosswalk is this close to its stripes, in cm
TRAFFIC_LINE_SMOOTHING = 7  # points, because dashes are drawn at odd angles
SUSPECTED_FAULT_TIME = 10.0  # in front of a light that does not change
# People outside the picture are forgotten after the time for the way of the last one out of the
# road, for the way of the next one into the picture, and so much more for the delays.
PERSON_APPEAR_TIME = 1.0
# In a sharp turn the whole way across can be outside the picture. Then the car waits so long for
# each of them, because they may walk one by one.
PERSON_BLIND_TIME = 3.0
EXPECTED_PERSON_SPEED = 6.0  # what the car expects of people, in cm per second
PEOPLE_MAX = 4              # at one crosswalk. Sometimes one person is remembered twice.
PERSON_ROAD_HALF = 12.5     # the widest way from the dashed line to where people wait, in cm
VISION_TIME = 0.02          # for one frame, used to show where the car can no longer stop
# The same for the real car, for which the place has to be found too. Measured with the video of a
# race on an old laptop, where vision takes about 0.07 s, and so every second frame is skipped.
LOCATED_VISION_TIME = 0.07
LOCATED_FRAME_RATE = 13.0

# --- Window of the virtual objects ----------------------------------------------------
AR_MAP_SIZE = (640, 420)    # the board is made as large as fits, in pixels
AR_MAP_MARGIN = 4.0         # around the board, because a light can stand beside it, in cm
AR_PAUSE_BEFORE_START = 1.0  # clicks are ignored for this time after the car has lost its place, or
                            # a click for an object could become its new start, in seconds
AR_REFRESH_MS = 60          # a faster window would take computing time from the driving

# --- Place on the board -----------------------------------------------------------------
# For virtual objects in front of the real car, see localizer.py. Tuned on the recordings of the
# three races. Lengths in cm, angles in radians.
PLACE_GUESSES = 600
PLACE_SEED = 1
PLACE_START_ERROR = 2.0     # along the lane, of the place that the user shows on the map. A
                            # standing car on a straight sees too little to correct a larger one.
PLACE_START_BESIDE = 1.0    # the same to the side
PLACE_START_TURNED = 0.12   # and of the direction in which the car stands
PLACE_START_MISFIT = 6.0    # a new start counts as bad until a few pictures agree with it
PLACE_SURE_PICTURES = 3     # so many sure pictures in a row before the car may drive. In them the
                            # objects are already drawn, so it sees a red light before it starts.
PLACE_SPREAD_MAX = 3.0      # with a larger spread the car stops. A good place has 1 to 2.
PLACE_MISFIT_MAX = 3.0      # also if the lines do not fit. A good place has about 0.3, a wrong one 6.
PLACE_MISFIT_GAIN = 0.2     # one bad picture must not stop the car
PLACE_LOST_TIME = 2.0       # after this many unsure seconds the user has to show the place again
# Random errors of the motion, for each cm that the car moves between two pictures.
PLACE_SPEED_ERROR = 0.3     # part of the distance
PLACE_AHEAD_ERROR = 0.3
PLACE_SIDE_ERROR = 0.25
PLACE_TURN_ERROR = 0.035
PLACE_CM_FOR_TURN = 7.0     # turning by one radian counts as moving by so many cm
# If the commands are not known, only the camera tells the speed. It goes to the measured one by
# this part, and without a measurement slowly to a usual speed.
PLACE_SEEN_SPEED_GAIN = 0.5
PLACE_USUAL_SPEED = 27.0    # cm per second, the mean of the races
PLACE_USUAL_SPEED_GAIN = 0.1
PLACE_REST = 0.05           # a standing car counts as moving by so much
PLACE_LONGEST_STEP = 3.0    # after a longer way the errors do not grow any more
# How the visible lines are compared with the board.
PLACE_VIEW = 30.0           # farther lines are not exact enough
PLACE_BORDER_POINTS = 60
PLACE_DASH_POINTS = 6       # on each dash
PLACE_DASH_IMPORTANCE = 2.5  # borders are 1. Only the dashes show how far the car is on a straight.
PLACE_FALSE_DASH_COST = 0.5
PLACE_ERROR_NEAR = 0.4      # expected error of a point close to the car,
PLACE_ERROR_FAR = 0.002     # which grows by this with the square of the distance
PLACE_ERRORS_MAX = 4.0      # a point with more than so many expected errors is just wrong
PLACE_SHARPNESS = 8.0       # how fast a guess loses weight with its cost
PLACE_USEFUL_SHARE = 0.6    # guesses are chosen again if fewer of them carry the weight
PLACE_BESIDE_FREE = 4.0     # a car this close to the dashed line costs nothing
PLACE_BESIDE_COST = 0.03    # for each cm more, squared
PLACE_TURNED_FREE = 0.8     # the same for the angle to the driving direction
PLACE_TURNED_COST = 3.0
PLACE_PIXELS_PER_CM = 4     # of the pictures of the board
PLACE_MARGIN = 25.0         # around the board in these pictures

# --- Benchmark ----------------------------------------------------------------
RACE_SECONDS = 60.0
VIDEOS_FOLDER = Path(__file__).resolve().parent.parent / "videos"

OUTPUT_FOLDER = Path(__file__).resolve().parent.parent / "output"
