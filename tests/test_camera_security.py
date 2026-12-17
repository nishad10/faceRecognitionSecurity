"""Tests that run without a camera, a screen or a real email account.

    python -m unittest discover -s tests -v
"""
import os
import shutil
import smtplib
import sys
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import camera_security  # noqa: E402
from recognizer import MATCH_THRESHOLD, FaceRecognizer  # noqa: E402

KNOWN = os.path.join(ROOT, "known_faces")
UNKNOWN = os.path.join(ROOT, "unknown_faces")


def variants(image):
    """Changed copies of a picture, so a match is not just the same file."""
    return {
        "mirrored": cv2.flip(image, 1),
        "half size": cv2.resize(image, None, fx=0.5, fy=0.5),
        "darker": cv2.convertScaleAbs(image, alpha=0.6, beta=0),
        "blurred": cv2.GaussianBlur(image, (9, 9), 0),
    }


class RecognizerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recognizer = FaceRecognizer()
        cls.names, cls.encodings = cls.recognizer.load_known_faces(KNOWN)

    def identify_all(self, image, names=None, encodings=None):
        names = self.names if names is None else names
        encodings = self.encodings if encodings is None else encodings
        return [self.recognizer.identify(encoding, names, encodings)
                for _, encoding in self.recognizer.find_faces(image)]

    def test_known_faces_are_loaded(self):
        self.assertEqual(self.names, ["biden", "obama"])
        self.assertEqual(len(self.encodings), 2)

    def test_sample_pictures_match_the_right_person(self):
        for person in ("biden", "obama"):
            image = cv2.imread(os.path.join(UNKNOWN, person + ".jpg"))
            self.assertEqual([name for name, _ in self.identify_all(image)], [person])

    def test_changed_copies_still_match(self):
        for person in ("biden", "obama"):
            image = cv2.imread(os.path.join(UNKNOWN, person + ".jpg"))
            for label, changed in variants(image).items():
                results = self.identify_all(changed)
                self.assertEqual([name for name, _ in results], [person], label)
                self.assertGreaterEqual(results[0][1], MATCH_THRESHOLD)

    def test_person_not_in_known_faces_is_unknown(self):
        only_biden = ([self.names[0]], [self.encodings[0]])
        image = cv2.imread(os.path.join(UNKNOWN, "obama.jpg"))
        results = self.identify_all(image, *only_biden)
        self.assertEqual([name for name, _ in results], ["Unknown"])
        self.assertLess(results[0][1], MATCH_THRESHOLD)

    def test_no_known_faces_means_unknown(self):
        image = cv2.imread(os.path.join(UNKNOWN, "obama.jpg"))
        self.assertEqual([name for name, _ in self.identify_all(image, [], [])], ["Unknown"])

    def test_picture_without_a_face(self):
        blank = np.full((480, 640, 3), 127, dtype=np.uint8)
        self.assertEqual(self.recognizer.find_faces(blank), [])

    def test_uploaded_face_is_used_without_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            known_dir = os.path.join(folder, "known_faces")
            shutil.copytree(KNOWN, known_dir)
            os.remove(os.path.join(known_dir, "obama.jpg"))
            source = os.path.join(folder, "picked.jpg")
            shutil.copyfile(os.path.join(UNKNOWN, "obama.jpg"), source)
            image = cv2.imread(source)

            names, encodings = self.recognizer.load_known_faces(known_dir)
            self.assertEqual(names, ["biden"])
            self.assertEqual(self.identify_all(image, names, encodings)[0][0], "Unknown")

            added = camera_security.add_known_face(source, "barack", known_dir)
            self.assertTrue(os.path.exists(source), "the original picture must stay")
            self.assertEqual(os.path.basename(added), "barack.jpg")

            names, encodings = self.recognizer.load_known_faces(known_dir)
            self.assertEqual(names, ["barack", "biden"])
            self.assertEqual(self.identify_all(image, names, encodings)[0][0], "barack")

    def test_add_known_face_rejects_bad_input(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                camera_security.add_known_face("", "someone", folder)
            with self.assertRaises(ValueError):
                camera_security.add_known_face(os.path.join(UNKNOWN, "obama.jpg"), " ", folder)
            with self.assertRaises(ValueError):
                camera_security.add_known_face(os.path.join(ROOT, "README.md"), "someone", folder)
            added = camera_security.add_known_face(
                os.path.join(UNKNOWN, "obama.jpg"), "../outside", folder)
            self.assertEqual(os.path.dirname(added), folder)


class WatchTests(unittest.TestCase):
    """Runs the real watch loop on a short video made from a sample picture."""

    @classmethod
    def setUpClass(cls):
        cls.recognizer = FaceRecognizer()
        cls.folder = tempfile.mkdtemp()
        frame = cv2.resize(cv2.imread(os.path.join(UNKNOWN, "obama.jpg")), (640, 800))
        cls.video = os.path.join(cls.folder, "clip.avi")
        writer = cv2.VideoWriter(cls.video, cv2.VideoWriter_fourcc(*"MJPG"), 10, (640, 800))
        for _ in range(10):
            writer.write(frame)
        writer.release()
        cls.only_biden = os.path.join(cls.folder, "known_faces")
        os.makedirs(cls.only_biden)
        shutil.copyfile(os.path.join(KNOWN, "biden.jpg"), os.path.join(cls.only_biden, "biden.jpg"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def run_watch(self, **kwargs):
        sent = []
        options = dict(source=self.video, show=False, recognizer=self.recognizer,
                       send_email=lambda *args: sent.append(args),
                       sender="from@example.com", receiver="to@example.com",
                       app_password="not a real password")
        options.update(kwargs)
        return camera_security.watch(**options), sent

    def test_known_face_gives_no_alert(self):
        (frames, alerts, emails), sent = self.run_watch(should_email=True, known_faces_dir=KNOWN)
        self.assertEqual((frames, alerts, emails), (10, 0, 0))
        self.assertEqual(sent, [])

    def test_unknown_face_alerts_and_emails_once(self):
        (frames, alerts, emails), sent = self.run_watch(
            should_email=True, known_faces_dir=self.only_biden)
        self.assertEqual(frames, 10)
        self.assertEqual(alerts, 5)  # every other frame is checked
        self.assertEqual(emails, 1)  # the rest fall inside the 30 second wait
        self.assertEqual(sent, [("from@example.com", "not a real password", "to@example.com")])

    def test_no_email_when_notifications_are_off(self):
        (_, alerts, emails), sent = self.run_watch(
            should_email=False, known_faces_dir=self.only_biden)
        self.assertEqual((alerts, emails), (5, 0))
        self.assertEqual(sent, [])

    def test_failed_email_does_not_stop_watching(self):
        def failing(*args):
            raise smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")
        (frames, alerts, emails), _ = self.run_watch(
            should_email=True, known_faces_dir=self.only_biden, send_email=failing)
        self.assertEqual((frames, alerts, emails), (10, 5, 0))

    def test_missing_camera_gives_clear_error(self):
        with self.assertRaises(RuntimeError):
            self.run_watch(source=os.path.join(self.folder, "missing.avi"))


class EmailTests(unittest.TestCase):
    def test_throttle(self):
        throttle = camera_security.AlertThrottle(30)
        self.assertTrue(throttle.ready(now=1000))
        throttle.mark_sent(now=1000)
        self.assertFalse(throttle.ready(now=1010))
        self.assertFalse(throttle.ready(now=1030))
        self.assertTrue(throttle.ready(now=1031))

    def test_send_alert_email_uses_starttls_and_app_password(self):
        """Nothing is sent: smtplib.SMTP is replaced by a stand-in."""
        with mock.patch("camera_security.smtplib.SMTP") as smtp:
            server = smtp.return_value.__enter__.return_value
            camera_security.send_alert_email(
                "from@example.com", "abcd efgh ijkl mnop", "to@example.com")
        smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=20)
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("from@example.com", "abcdefghijklmnop")
        message = server.send_message.call_args[0][0]
        self.assertEqual(message["From"], "from@example.com")
        self.assertEqual(message["To"], "to@example.com")
        self.assertEqual(message["Subject"], "Face Recognition Security Alert")
        self.assertIn("UNKNOWN FACE FOUND", message.get_content())


if __name__ == "__main__":
    unittest.main()
