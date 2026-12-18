"""The facecam split layout: the AI's frames are voted on, the face and the game are cropped, and the layout falls back
to the classic one when there is no webcam. Runs against the code directly; no AI, no network."""
import os
import sys
import tempfile

os.environ["PEAKCUT_DATA"] = tempfile.mkdtemp(prefix="pc-split-")
os.environ["DATABASE_URL"] = ""
sys.path.insert(0, ".")
from studio import facecam as f, render, templates  # noqa: E402

fails = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  {extra}" if extra and not ok else ""))
    ok or fails.append(name)


def cam(box=(0.02, 0.03, 0.24, 0.25), face=(0.08, 0.06, 0.18, 0.2)):
    return {"cam": box, "face": face}


# --- the vote
same = [cam(), cam((0.021, 0.031, 0.241, 0.251)), cam((0.019, 0.029, 0.239, 0.249)), cam(), cam()]
v = f.vote(same)
check("five frames that agree give the webcam", bool(v) and v["votes"] == 5 and v["of"] == 5, str(v))
check("the answer is the middle of the boxes", bool(v) and abs(v["cam"][0] - 0.02) < 0.003, str(v))
v = f.vote([{}, cam(), cam(), cam(), {}])           # camera full screen in two frames (the opening, say)
check("frames with no separate webcam don't count against it", bool(v) and v["votes"] == 3, str(v))
check("two of five is not most of them", f.vote([{}, {}, cam(), cam(), {}]) is None)
check("a podcast (no webcam anywhere) gives nothing", f.vote([{}] * 5) is None)
check("boxes in different places don't agree", f.vote([cam((0.0, 0.0, 0.2, 0.2)), cam((0.7, 0.7, 0.95, 0.95)), cam((0.0, 0.7, 0.2, 0.95)),
                                                      cam((0.7, 0.0, 0.95, 0.2)), cam((0.4, 0.4, 0.6, 0.6))]) is None)
check("frames the AI could not answer are not counted", f.vote([None, None, cam(), cam(), cam()])["of"] == 3)
check("no answers at all gives nothing", f.vote([None] * 5) is None and f.vote([]) is None)
check("frames are spread over the whole video", f._spread(1000, 5) == [100, 300, 500, 700, 900])

# --- a video fetched only in pieces (no file): frames come from frame_at, at moments spread over its whole length
seen = []
def frame_at(t):
    seen.append(t)
    return b"x" if t != 3000 else b""                 # one piece that could not be fetched
got = f.find_split(None, ask=lambda jpeg: cam(), frame_at=frame_at, duration=5000)
check("pieces are fetched at five moments over the whole video", seen == [500, 1500, 2500, 3500, 4500] or len(seen) == 5 and seen[0] < 1000 and seen[-1] > 4000, str(seen))
check("the webcam is found from pieces alone", bool(got) and got["of"] == 5, str(got))
check("without a file or a length there is nothing to look at", f.find_split(None, frame_at=frame_at) is None)

# --- one frame's answer is checked
big = {"found": True, "cam_box_2d": [0, 0, 1000, 1000], "face_box_2d": [200, 300, 600, 700]}
import json  # noqa: E402
from studio import ai  # noqa: E402
ai.see = lambda prompt, jpeg, timeout=None: (json.dumps(big), 0, 0)
check("a camera that fills the screen is not a webcam", f._ask_split(b"x") == {})
big = {"found": True, "cam_box_2d": [30, 20, 250, 240], "face_box_2d": [60, 80, 200, 180]}
got = f._ask_split(b"x")
check("a webcam box and its face are read", got["cam"] == (0.02, 0.03, 0.24, 0.25) and got["face"] == (0.08, 0.06, 0.18, 0.2), str(got))
big = {"found": True, "cam_box_2d": [30, 20, 250, 240], "face_box_2d": [700, 700, 900, 900]}
check("a face outside the webcam is dropped", f._ask_split(b"x")["face"] is None)
big = {"found": False}
check("found false is no webcam", f._ask_split(b"x") == {})

# --- the crops (1920x1080 source)
W, H = 1920, 1080
c = f.face_crop((0.02, 0.03, 0.24, 0.25), (0.08, 0.06, 0.18, 0.2), W, H)
check("the face crop has the top picture's shape (3:2)", abs(c["w"] * W / (c["h"] * H) - 1.5) < 0.02, str(c))
check("the face crop stays inside the webcam", c["x"] >= 0.02 - 1e-6 and c["x"] + c["w"] <= 0.24 + 1e-6 and c["y"] >= 0.03 - 1e-6 and c["y"] + c["h"] <= 0.25 + 1e-6, str(c))
check("the face is inside the crop", c["x"] < 0.08 and c["x"] + c["w"] > 0.18 and c["y"] < 0.06 and c["y"] + c["h"] > 0.2, str(c))
g = f.game_crop((0.02, 0.03, 0.24, 0.25), W, H)
check("the game crop has the bottom picture's shape (0.9)", abs(g["w"] * W / (g["h"] * H) - 0.9) < 0.01, str(g))
check("the game crop does not touch the webcam", g["x"] >= 0.24 or g["x"] + g["w"] <= 0.02, str(g))
g2 = f.game_crop((0.30, 0.03, 0.70, 0.40), W, H)         # a webcam in the middle of the top
check("a webcam in the middle still stays out of the game", g2["x"] >= 0.70 - 1e-6 or g2["x"] + g2["w"] <= 0.30 + 1e-6, str(g2))
g3 = f.game_crop(None, W, H)
check("with no webcam the game is cropped from the centre", abs(g3["x"] + g3["w"] / 2 - 0.5) < 0.01)
check("the plan holds both parts", set(f.split_plan({"cam": (0.02, 0.03, 0.24, 0.25), "face": None}, W, H)) == {"cam", "game"})

# --- the look
base = templates.clean_look({"layout": "facecam"})
check("facecam is a known layout", base["layout"] == "facecam")
check("facecam is in the render layouts", "facecam" in render.LAYOUTS)
look = render.split_look(base, f.split_plan({"cam": (0.02, 0.03, 0.24, 0.25), "face": (0.08, 0.06, 0.18, 0.2)}, W, H))
check("the cam is the top 37.5%", look["cam"]["w"] == 100 and look["cam"]["h"] == 37.5 and look["cam"]["y"] == 0, str(look["cam"]))
check("no heading across the top", look["hook"]["show"] is False)
check("the captions are big and white with a thick edge", look["cap"]["size"] >= 140 and look["cap"]["outline"] >= 10 and look["cap"]["color"] == "FFFFFF")
plan = render.cam_plan(look["cam"], look["cam_src"], W, H)
check("the cam is stacked on top and the captions sit on the seam", plan["stack"] and plan["seam"] == 720 and plan["bh"] == 720, str(plan))
check("no webcam: the classic layout", render.split_look(base, None)["layout"] == "blur" and render.split_look(base, {})["cam"] is None)
check("other layouts are left alone", render.split_look(templates.clean_look({"layout": "crop"}), None)["layout"] == "crop")
check("the quality needed is 1080", render.needed_height(base) == 1080)

print()
print("FAILED: " + ", ".join(fails) if fails else "  All checks passed")
sys.exit(1 if fails else 0)
