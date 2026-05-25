from __future__ import annotations

from typing import Protocol, Any

from .presence import Detection


class PersonDetector(Protocol):
    def detect(self, frame: Any) -> list[Detection]:
        ...


class DisabledDetector:
    def __init__(self, reason: str):
        self.reason = reason

    def detect(self, frame: Any) -> list[Detection]:
        return []


class YoloPersonDetector:
    def __init__(self, model_name: str, confidence: float):
        from ultralytics import YOLO

        self.model = YOLO(model_name)
        self.confidence = confidence

    def detect(self, frame: Any) -> list[Detection]:
        height, width = frame.shape[:2]
        results = self.model.predict(frame, classes=[0], conf=self.confidence, verbose=False)
        detections: list[Detection] = []

        for result in results:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue

            xyxy = boxes.xyxy.cpu().numpy()
            confidences = boxes.conf.cpu().numpy()
            classes = boxes.cls.cpu().numpy()

            for coords, confidence, class_id in zip(xyxy, confidences, classes):
                if int(class_id) != 0:
                    continue
                x1, y1, x2, y2 = coords
                detections.append(
                    Detection(
                        label="person",
                        confidence=float(confidence),
                        x1=_clamp(float(x1) / width),
                        y1=_clamp(float(y1) / height),
                        x2=_clamp(float(x2) / width),
                        y2=_clamp(float(y2) / height),
                    )
                )

        return detections


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))

