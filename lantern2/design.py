"""Fixed scope shared by the experiment, verification and offline lab."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "v2"
FITS = (113, 227, 331, 449, 557)
LOADS = (2, 3, 4, 5, 6)
DEV = ("relay", "offset")
HELD = ("turntable", "switchyard")
PANELS = ("primary", "confirmation")
STRESS = ("clean", "blackout", "invert", "burst", "volatile", "silent", "permuted")
ARMS = ("S3", "P4", "P6", "NOW", "LAST", "SUM", "LEAK", "TRUST", "RULE",
        "CUE", "ECHO", "MUTE", "INVERT")
CONTROLS = ("LEAK", "LAST", "SUM", "NOW", "P4", "P6", "S3", "TRUST", "RULE", "CUE")
DECISIONS = (12, 17, 30, 35)
HORIZON = 40
TRAIN = 128
VALID = 64
TEST = 1024
PROBE = 64
VERSION = "LNT2-r1"
