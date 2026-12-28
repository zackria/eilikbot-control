"""The robot's built-in items: numbering, songs and the vendor app's ID list."""
import json
import sys

CATALOG = ("/Applications/EnergizeLab.app/Contents/Frameworks/resource/EL/"
           "firmware_info.json")
CATALOG_KINDS = {"a": "motion (servo actions)", "e": "face (128x64 animation)", "w": "sound (WAV)"}
SONG = "6/07/05/02"  # longest stock audio, about 170 s
SONGS = [SONG, "6/07/05/01", "6/07/01/01", "6/07/01/02",
         "6/07/02/01", "6/07/03/01", "6/07/04/01"]
SOUND_ONLY = 2_000_000_000  # added to the ID: patched firmware skips motion
SILENCE = 1  # an item with no files: asking for it interrupts whatever is playing


def routine_number(path):
    digits = path.replace("/", "")
    if len(digits) != 7 or not digits.isdigit():
        raise ValueError('expected a catalog path such as "6/07/05/02", got %r' % path)
    return int(digits)


def path_to_number(path):
    parts = path.strip("/").split("/")
    if len(parts) < 2 or not all(p.isdigit() for p in parts[1:]):
        sys.exit("path must look like e/1/10/00/23")
    return parts[0], int("".join(parts[1:]))


def catalog_identity(path):
    try:
        with open(path) as source:
            info = json.load(source)["info"]
        return {"model": int(info["model"]),
                "firmware": int(info["latest_firmware"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def routines(path=CATALOG):
    """IDs that have motion, face and sound; the songs if the app is not installed."""
    try:
        with open(path) as source:
            ids = json.load(source)["resource"]
        kinds = [{i[2:] for i in ids if i.startswith(k)} for k in ("a/", "e/", "w/")]
        return sorted(set.intersection(*kinds)) or SONGS
    except (OSError, ValueError, KeyError):
        return SONGS
