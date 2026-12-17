"""Face detection and recognition helpers (no GUI, no camera, no email).

Uses the two face models that ship with the OpenCV model zoo:

* YuNet  - finds faces in an image
* SFace  - turns a face into a 128 number "encoding" that can be compared

Two encodings of the same person have a high cosine similarity. OpenCV's
suggested cut-off for SFace is 0.363: at or above it we call it a match.

Run this file directly to check a picture against the known_faces folder:

    python recognizer.py unknown_faces/obama.jpg
"""
import hashlib
import os
import sys
import urllib.request

import cv2
import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
KNOWN_FACES_DIR = os.path.join(BASE_DIR, "known_faces")
MODELS_DIR = os.path.join(BASE_DIR, "models")
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")

# Cosine similarity needed to call two faces the same person (OpenCV's value for SFace).
MATCH_THRESHOLD = 0.363
# Faces are looked for on a copy of the image no bigger than this (pixels, longest side).
MAX_SIDE = 640
# YuNet detection settings: min confidence, overlap threshold, max candidates.
SCORE_THRESHOLD = 0.8
NMS_THRESHOLD = 0.3
TOP_K = 5000

# OpenCV 5 prints a harmless warning each time a model is loaded; keep the output clean.
try:
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
except AttributeError:
    pass

_ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models"
# name -> (download url, sha256 of the real file)
MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        _ZOO + "/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "face_recognition_sface_2021dec.onnx": (
        _ZOO + "/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
}


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_models(models_dir=MODELS_DIR):
    """Download the two model files on first use and check their checksums."""
    os.makedirs(models_dir, exist_ok=True)
    paths = {}
    for name, (url, expected) in MODELS.items():
        path = os.path.join(models_dir, name)
        if not (os.path.exists(path) and _sha256(path) == expected):
            print("Downloading " + name + " ...")
            tmp_path = path + ".part"
            urllib.request.urlretrieve(url, tmp_path)
            if _sha256(tmp_path) != expected:
                os.remove(tmp_path)
                raise RuntimeError(
                    "Checksum mismatch for " + name + ". Download it by hand from "
                    + url + " into " + models_dir)
            os.replace(tmp_path, path)
        paths[name] = path
    return paths


class FaceRecognizer:
    """Finds faces in BGR images (what OpenCV gives you) and encodes them."""

    def __init__(self, models_dir=MODELS_DIR):
        paths = ensure_models(models_dir)
        self.detector = cv2.FaceDetectorYN.create(
            paths["face_detection_yunet_2023mar.onnx"], "", (320, 320),
            SCORE_THRESHOLD, NMS_THRESHOLD, TOP_K)
        self.encoder = cv2.FaceRecognizerSF.create(
            paths["face_recognition_sface_2021dec.onnx"], "")

    def find_faces(self, image):
        """Return a list of (box, encoding) for every face in a BGR image.

        box is (left, top, right, bottom) in pixels of the image passed in.
        """
        height, width = image.shape[:2]
        scale = min(1.0, MAX_SIDE / float(max(height, width)))
        small = image
        if scale < 1.0:
            small = cv2.resize(image, (int(round(width * scale)), int(round(height * scale))))
        self.detector.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self.detector.detect(small)
        results = []
        if faces is None:
            return results
        for face in faces:
            encoding = self.encoder.feature(self.encoder.alignCrop(small, face)).copy()
            x, y, w, h = face[:4] / scale
            left, top = max(int(x), 0), max(int(y), 0)
            right, bottom = min(int(x + w), width), min(int(y + h), height)
            results.append(((left, top, right, bottom), encoding))
        return results

    def similarity(self, encoding_a, encoding_b):
        """Cosine similarity of two encodings: higher means more alike."""
        return float(self.encoder.match(encoding_a, encoding_b, cv2.FaceRecognizerSF_FR_COSINE))

    def load_known_faces(self, directory=KNOWN_FACES_DIR):
        """Encode every picture in the known faces folder.

        Returns (names, encodings). The name is the file name without its
        extension. Pictures with no detectable face are skipped.
        """
        names, encodings = [], []
        for filename in list_known_images(directory):
            image = cv2.imread(os.path.join(directory, filename))
            if image is None:
                print("Skipping " + filename + ": could not read the image")
                continue
            faces = self.find_faces(image)
            if not faces:
                print("Skipping " + filename + ": no face found in it")
                continue
            # If a picture has several faces, use the biggest one.
            box, encoding = max(faces, key=lambda f: (f[0][2] - f[0][0]) * (f[0][3] - f[0][1]))
            names.append(os.path.splitext(filename)[0])
            encodings.append(encoding)
        return names, encodings

    def identify(self, encoding, known_names, known_encodings):
        """Return (name, similarity) of the closest known face.

        name is "Unknown" when nothing reaches MATCH_THRESHOLD (or when there
        are no known faces at all).
        """
        if not known_encodings:
            return "Unknown", 0.0
        scores = [self.similarity(encoding, known) for known in known_encodings]
        best = int(np.argmax(scores))
        if scores[best] >= MATCH_THRESHOLD:
            return known_names[best], scores[best]
        return "Unknown", scores[best]


def list_known_images(directory=KNOWN_FACES_DIR):
    """Sorted image file names in the known faces folder."""
    if not os.path.isdir(directory):
        return []
    return sorted(name for name in os.listdir(directory)
                  if name.lower().endswith(IMAGE_EXTENSIONS))


def main(argv):
    if len(argv) < 2:
        print("Usage: python recognizer.py <image> [<image> ...]")
        return 2
    recognizer = FaceRecognizer()
    names, encodings = recognizer.load_known_faces()
    print("Known faces: " + (", ".join(names) if names else "(none)"))
    for path in argv[1:]:
        image = cv2.imread(path)
        if image is None:
            print(path + ": could not read the image")
            continue
        faces = recognizer.find_faces(image)
        print(path + ": " + str(len(faces)) + " face(s) found")
        for box, encoding in faces:
            name, _ = recognizer.identify(encoding, names, encodings)
            scores = ", ".join(
                known + " " + format(recognizer.similarity(encoding, known_encoding), ".3f")
                for known, known_encoding in zip(names, encodings))
            print("  face at " + str(box) + " -> " + name + "  (similarity: " + scores + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
