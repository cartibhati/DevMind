# Sentinel Vision
**Timeframe:** 2025-02-10 -> 2025-07-18 (64 commits)

## Description
Sentinel Vision is an edge computer-vision perimeter alert system built by Alex Rivera. It processes RTSP camera streams at 25 FPS, detects safety-zone intrusions using YOLOv8-nano, and dispatches webhook alerts with annotated frame snapshots.

## Tech Stack
* Python 3.11, FastAPI, OpenCV, Ultralytics YOLOv8, Docker, SQLite

## Key Outcome
Reduced false-positive motion alerts by 68% compared to frame-differencing baselines on a 12-hour warehouse test stream.

