"""MediaPipe measurements on video. Coordinates are normalized to the source."""
from pathlib import Path
import hashlib
import os
import tempfile
import urllib.request

import cv2 as cv
import numpy as np

URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
DIGEST = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"


def model_bytes():
    folder = Path(os.getenv("LOCALAPPDATA") or Path.home()/".cache") / "AstraFaceLab"
    folder.mkdir(exist_ok=True, parents=True)
    file = folder/"face_landmarker-v1.task"
    if not file.is_file():
        with urllib.request.urlopen(URL, timeout=60) as response:
            data = response.read(6_000_000)
        if hashlib.sha256(data).hexdigest() != DIGEST:
            raise ValueError("臉部模型下載失敗，請檢查網路。")
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(file)
    data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("臉部模型未通過檔案檢查，請清除模型快取。")
    return data


class Tracker:
    """One prominent face, no biometric identification or cross-shot identity matching."""
    def __init__(self, model=None):
        import mediapipe as mp
        self.mp = mp
        vision = mp.tasks.vision
        opts = vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model or model_bytes()),
            running_mode=vision.RunningMode.VIDEO, num_faces=1,
            min_face_detection_confidence=.38, min_face_presence_confidence=.48,
            min_tracking_confidence=.45)
        self.engine = vision.FaceLandmarker.create_from_options(opts)

    def close(self):
        self.engine.close()

    def measure(self, frame, t, crop=None):
        h,w = frame.shape[:2]
        x,y,x2,y2 = (0,0,w,h) if crop is None else crop
        part = frame[y:y2,x:x2]
        if max(part.shape[:2]) > 864:
            factor = 864/max(part.shape[:2])
            part = cv.resize(part, None, fx=factor, fy=factor, interpolation=cv.INTER_LINEAR)
        rgb = cv.cvtColor(part, cv.COLOR_BGR2RGB)
        result = self.engine.detect_for_video(self.mp.Image(
            image_format=self.mp.ImageFormat.SRGB, data=rgb), round(t*1000))
        if not result.face_landmarks:
            return None
        pts = np.float32([(p.x, p.y, p.z) for p in result.face_landmarks[0]])
        pts[:,0] = (pts[:,0]*(x2-x) + x)/w
        pts[:,1] = (pts[:,1]*(y2-y) + y)/h
        pts[:,2] *= (x2-x)/w
        return pts
