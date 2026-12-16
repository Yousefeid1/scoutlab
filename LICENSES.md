# Licences

This repository is mixed-licence. Read this before reusing any part of it.

## Code
All source code in this repository is under the MIT licence; see [LICENSE](LICENSE).

## Model weights: NOT covered by the MIT licence
`models/vision/yolov8n512.onnx` is an ONNX export of the **YOLOv8n** detection
weights published by Ultralytics (https://github.com/ultralytics/ultralytics).
Those weights, and this export of them, are licensed under **AGPL-3.0**, not MIT.
The MIT grant in this repository does **not** extend to that file.

In practice: if you redistribute this repository, or run the model as part of a
network service, the AGPL-3.0 obligations for the model and for works that
combine with it apply. For commercial or closed use, buy a licence from
Ultralytics rather than relying on this file.

Where it came from: exported with `ultralytics` from the stock `yolov8n.pt` at
image size 512, opset 12, no fine-tuning, then run through `onnxruntime`.

## Data
StatsBomb open data is used under the StatsBomb open-data terms: free for research
and study, with attribution. See the Data and licence section of README_EN.md.

## Demo video
`scoutlab/vision/assets/demo_u17_nzcan.mp4` is a trimmed and annotated derivative
of a Wikimedia Commons file under **CC BY-SA 4.0**; source, photographer and the
share-alike note are in `scoutlab/vision/assets/ATTRIBUTION.md`.
