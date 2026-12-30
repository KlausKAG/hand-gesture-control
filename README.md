# Hand Gesture Control

A Python script that uses the webcam to detect my hand and open programs depending on how many fingers I show.

Demo: [watch the video here] (https://drive.google.com/file/d/10eUjAaGUypTo34DlufK3IfEglRIJZk4F/view?usp=sharing)

## How it works

- OpenCV reads the webcam and MediaPipe finds 21 points on the hand (I did not train this model).
- A finger counts as raised if its tip is farther from the wrist than its middle joint. The thumb is ignored.
- Closed fist = activates the program. After 5 seconds without a command, it goes back to inactive.
- A gesture has to be held for 0.8 seconds, and it only fires once.

## Gestures

| Gesture | Action |
| --- | --- |
| Closed fist | Activate |
| 1 finger | Open Google in Chrome |
| 2 fingers | Open VS Code |
| 3 fingers | Open Claude |
| 4 fingers | Quit |

## Run it

```
pip install -r requirements.txt
python gestos_maos_v3.py
```

The hand model is downloaded automatically on the first run. Tested only on Windows (Python [version]).

## Limitations

- Fixed thresholds, so it can fail with bad light or an unusual hand pose.
- I have not measured the accuracy yet.
- Only one hand, and Chrome and VS Code need to be installed.

## Next steps

Record labeled samples of each gesture, measure how often the rule is right, and compare it with a small model trained on the hand points.
