import sys
import cv2

path = sys.argv[1]
cap = cv2.VideoCapture(path)
fps = cap.get(cv2.CAP_PROP_FPS) or 25
prev = None
cuts = [0.0]
i = 0
while True:
    ok, frame = cap.read()
    if not ok:
        break
    small = cv2.resize(frame, (160, 160))
    if prev is not None:
        diff = float(cv2.absdiff(small, prev).mean())
        if diff > 16:
            cuts.append(i / fps)
    prev = small
    i += 1
cap.release()
holds = [round(cuts[n + 1] - cuts[n], 3) for n in range(len(cuts) - 1)]
print("frames", i, "fps", fps, "cuts", len(cuts))
print("holds", holds)
if holds:
    ordered = sorted(holds)
    print("median", ordered[len(ordered) // 2], "mean", round(sum(holds) / len(holds), 3))
