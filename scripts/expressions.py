"""Local YuNet detection and seven-way appearance classification. No recognition."""
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

import cv2 as cv
import numpy as np

REV = "48b10fa505aeb51fbd127fc60a5c660040e823b7"
BASE = f"https://media.githubusercontent.com/media/opencv/opencv_zoo/{REV}/models/"
MODELS = (
    ("face_detection_yunet/face_detection_yunet_2023mar.onnx",
     "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    ("facial_expression_recognition/facial_expression_recognition_mobilefacenet_2022july.onnx",
     "4f61307602fc089ce20488a31d4e4614e3c9753a7d6c41578c854858b183e1a9"),
)
LABELS = ("angry", "disgust", "fearful", "happy", "neutral", "sad", "surprised")
# Canonical eye, nose and mouth locations for the OpenCV Zoo 112x112 input.
TARGET = np.float32([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                     [41.5493, 92.3655], [70.7299, 92.2041]])


def get_models(folder, offline):
    folder.mkdir(exist_ok=True, parents=True)
    buffers = []
    for key, digest in MODELS:
        path = folder / Path(key).name
        if not path.exists():
            if offline:
                raise ValueError(f"Offline model missing: {path.name}. Run once without --offline.")
            print(f"Downloading OpenCV model: {path.name}", flush=True)
            with urlopen(BASE + key, timeout=60) as src:
                content = src.read(6_000_000)
            if sha256(content).hexdigest() != digest:
                raise ValueError("Model download failed integrity check. Check proxy or network.")
            with NamedTemporaryFile(dir=folder, delete=False) as tmp:
                tmp.write(content)
            Path(tmp.name).replace(path)
        content = path.read_bytes()
        if sha256(content).hexdigest() != digest:
            raise ValueError(f"Wrong SHA-256 for {path.name}. Check cache or select a new --models path.")
        # OpenCV's Windows file APIs may fail on non-ASCII paths. Verify and
        # import the exact same in-memory bytes in any user profile.
        buffers.append(np.frombuffer(content, dtype=np.uint8))
    return buffers


def classify(logits):
    logits = np.asarray(logits, dtype=float).ravel()
    if len(logits) != len(LABELS) or not np.all(np.isfinite(logits)):
        raise ValueError("Unexpected expression model output")
    weights = np.exp(logits - logits.max())
    weights /= weights.sum()
    runner, winner = np.argsort(weights)[-2:]
    # Uncalibrated support for a visual class. Never report this as a probability.
    if weights[winner] < 0.60 or weights[winner] - weights[runner] < 0.20:
        return None
    return LABELS[winner]


class Expressions:
    def __init__(self, models, size):
        self.detector = cv.FaceDetectorYN.create("onnx", models[0], np.empty(0, np.uint8),
                                               size, 0.80, 0.3, 500)
        self.net = cv.dnn.readNetFromONNX(models[1])

    def inspect(self, frame):
        _, faces = self.detector.detect(frame)
        count = 0 if faces is None else len(faces)
        result = dict(faces=count, box=None, label=None, status="missing")
        if not count:
            return result
        candidates = sorted(faces, key=lambda x: x[2] * x[3], reverse=True)
        primary = candidates[0]
        x, y, w, h = map(float, primary[:4])
        if count > 1 and candidates[1][2] * candidates[1][3] >= 0.7 * w * h:
            return dict(result, status="ambiguous")
        height, width = frame.shape[:2]
        x1, y1 = max(0, x) / width, max(0, y) / height
        x2, y2 = min(width, x+w) / width, min(height, y+h) / height
        result["box"] = [round(z, 5) for z in (x1, y1, x2-x1, y2-y1)]
        if min(w, h) < 52 or (x2-x1)*(y2-y1)*width*height < 0.9*w*h:
            return dict(result, status="small")
        lm = primary[4:14].reshape(5, 2)
        eyes = lm[1] - lm[0]
        if np.linalg.norm(eyes) < 18:
            return dict(result, status="small")
        nose = float((lm[2] - lm[0]) @ eyes / (eyes @ eyes))
        if not 0.08 <= nose <= 0.92:
            return dict(result, status="profile")
        transform, _ = cv.estimateAffinePartial2D(lm, TARGET, method=cv.LMEDS)
        if transform is None:
            return dict(result, status="uncertain")
        face = cv.warpAffine(frame, transform, (112, 112))
        blob = cv.dnn.blobFromImage(face, 1/127.5, (112, 112), (127.5,) * 3, swapRB=True)
        self.net.setInput(blob)
        label = classify(self.net.forward())
        return dict(result, label=label, status="ok" if label else "uncertain")
