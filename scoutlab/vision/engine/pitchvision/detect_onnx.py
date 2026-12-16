"""كشف اللاعبين/الكرة بـONNX بدل torch.

السبب: torch لوحده بياكل حوالي 300 ميجا رام قبل أي استنتاج، وده اللي بيمنع المحرك
من إنه يشتغل على سيرفر مجاني 512 ميجا. الموديل نفسه (yolov8n) صغير؛ اللي تقيل هو
الـruntime. onnxruntime بيدي نفس المخرجات بحجم أصغر بكتير.

الفكرة: نفس المعالجة اللاحقة بالحرف (filter_detections) عشان المقارنة تبقى عادلة.
"""
from __future__ import annotations

import cv2
import numpy as np

from .detect import Detection, filter_detections


class OnnxDetector:
    """نفس واجهة Detector، بس الاستنتاج على onnxruntime."""

    def __init__(self, cfg, weights: str | None = None, providers=None):
        import onnxruntime as ort

        self.cfg = cfg
        path = weights or (str(cfg.weights)[:-5] + ".onnx" if str(cfg.weights).endswith(".pt")
                           else str(cfg.weights))
        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(path, sess_options=so,
                                            providers=providers or ["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.size = int(cfg.imgsz)

    def _letterbox(self, frame: np.ndarray):
        h, w = frame.shape[:2]
        r = min(self.size / h, self.size / w)
        nh, nw = int(round(h * r)), int(round(w * r))
        resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((self.size, self.size, 3), 114, np.uint8)
        top, left = (self.size - nh) // 2, (self.size - nw) // 2
        canvas[top:top + nh, left:left + nw] = resized
        return canvas, r, left, top

    def detect(self, frame: np.ndarray, pitch_mask: np.ndarray | None = None
               ) -> tuple[list[Detection], list[Detection]]:
        canvas, r, left, top = self._letterbox(frame)
        blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))[None]
        out = self.session.run(None, {self.input_name: blob})[0]        # (1, 84, N)
        pred = out[0].T                                                 # (N, 84)
        boxes = pred[:, :4]
        scores = pred[:, 4:]
        cls = scores.argmax(axis=1)
        conf = scores[np.arange(len(scores)), cls]
        keep = (conf >= self.cfg.conf) & ((cls == self.cfg.person_class) | (cls == self.cfg.ball_class))
        boxes, conf, cls = boxes[keep], conf[keep], cls[keep]
        if len(boxes) == 0:
            return [], []
        # xywh (centre) في إحداثيات الـletterbox -> xyxy في إحداثيات الفيديو
        cx, cy, bw, bh = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
        x1 = (cx - bw / 2 - left) / r
        y1 = (cy - bh / 2 - top) / r
        x2 = (cx + bw / 2 - left) / r
        y2 = (cy + bh / 2 - top) / r
        xyxy = np.stack([x1, y1, x2, y2], axis=1)
        idx = cv2.dnn.NMSBoxes([[float(a), float(b), float(c - a), float(d - b)]
                                for a, b, c, d in xyxy], conf.tolist(),
                               float(self.cfg.conf), float(self.cfg.iou))
        if len(idx) == 0:
            return [], []
        idx = np.array(idx).reshape(-1)
        xyxy, conf, cls = xyxy[idx], conf[idx], cls[idx]
        h_img, w_img = frame.shape[:2]
        return filter_detections(self.cfg, xyxy, conf, cls.astype(int), h_img, w_img, pitch_mask)
