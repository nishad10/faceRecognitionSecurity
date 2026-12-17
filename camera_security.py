"""Camera security: watch a camera and email an alert when an unknown face shows up.

Start it with:

    python camera_security.py

A small window opens where you can add pictures of people you know, fill in
the email settings and start watching. Press q in the video window to stop.
"""
import argparse
import os
import shutil
import smtplib
import ssl
import sys
import time
from email.message import EmailMessage

import cv2

from recognizer import IMAGE_EXTENSIONS, KNOWN_FACES_DIR, FaceRecognizer, list_known_images

########### EMAIL SETTINGS ###########
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587  # For starttls
ALERT_SUBJECT = "Face Recognition Security Alert"
ALERT_BODY = "ALERT!! UNKNOWN FACE FOUND!"
# Wait at least this long between two alert emails so you do not get spammed.
ALERT_INTERVAL_SECONDS = 30

# The email boxes in the window are pre-filled from these environment
# variables if they are set, so you do not have to type them every time.
ENV_SENDER = "CAMERA_SECURITY_SENDER"
ENV_RECEIVER = "CAMERA_SECURITY_RECEIVER"
ENV_APP_PASSWORD = "CAMERA_SECURITY_APP_PASSWORD"


def add_known_face(source_path, name, directory=KNOWN_FACES_DIR):
    """Copy a picture into the known faces folder under the person's name.

    Returns the new path. The original file is left where it is.
    """
    name = (name or "").strip()
    if not source_path or not name:
        raise ValueError("Need both a picture and a name")
    extension = os.path.splitext(source_path)[1].lower()
    if extension not in IMAGE_EXTENSIONS:
        raise ValueError("Picture must be one of: " + ", ".join(IMAGE_EXTENSIONS))
    # Keep only the last part so a name can not point outside the folder.
    name = os.path.basename(name.replace("\\", "/"))
    if not name:
        raise ValueError("Need both a picture and a name")
    os.makedirs(directory, exist_ok=True)
    destination = os.path.join(directory, name + extension)
    shutil.copyfile(source_path, destination)
    return destination


def send_alert_email(sender, app_password, receiver):
    """Send the alert through Gmail. Raises if the login or send fails."""
    message = EmailMessage()
    message["Subject"] = ALERT_SUBJECT
    message["From"] = sender
    message["To"] = receiver
    message.set_content(ALERT_BODY)
    context = ssl.create_default_context()
    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=20) as server:
        server.starttls(context=context)
        # Google shows app passwords in groups of four with spaces in between.
        server.login(sender, app_password.replace(" ", ""))
        server.send_message(message)


class AlertThrottle:
    """Allows one alert, then blocks further ones until the interval has passed."""

    def __init__(self, interval_seconds=ALERT_INTERVAL_SECONDS):
        self.interval_seconds = interval_seconds
        self.last_sent = None

    def ready(self, now=None):
        now = time.time() if now is None else now
        return self.last_sent is None or now - self.last_sent > self.interval_seconds

    def mark_sent(self, now=None):
        self.last_sent = time.time() if now is None else now


def open_settings_window():
    """Show the start window. Returns the chosen settings, or None on Exit."""
    import tkinter as tk
    import tkinter.simpledialog
    from tkinter import messagebox
    from tkinter.filedialog import askopenfilename

    result = {"run": False}
    window = tk.Tk()  # Makes main window
    window.title("Camera Security")
    window.geometry("650x500")

    tk.Label(window, text="Most Recent list of known faces",
             font="Helvetica 12 bold").grid(column=2, row=0, pady=10)
    known_faces_frame = tk.Frame(window)
    known_faces_frame.grid(column=1, row=1, columnspan=3)

    def refresh_known_faces():
        for child in known_faces_frame.winfo_children():
            child.destroy()
        for index, filename in enumerate(list_known_images()):
            tk.Label(known_faces_frame, text=filename).grid(
                column=index % 4, row=index // 4, padx=10, pady=5)

    def upload_image():
        filename = askopenfilename(
            filetypes=[("Pictures", "*.jpg *.jpeg *.png"), ("All files", "*.*")])
        if not filename:
            return
        answer = tkinter.simpledialog.askstring(
            "Input", "What is the name of this person?", parent=window)
        if not answer:
            return
        try:
            add_known_face(filename, answer)
        except (OSError, ValueError) as error:
            messagebox.showerror("Upload Image", str(error), parent=window)
            return
        refresh_known_faces()

    def run_program():
        result["run"] = True
        window.quit()

    refresh_known_faces()

    sender = tk.StringVar(value=os.environ.get(ENV_SENDER, ""))  # Sender Email variable
    receiver = tk.StringVar(value=os.environ.get(ENV_RECEIVER, ""))  # Receiver Email variable
    app_password = tk.StringVar(value=os.environ.get(ENV_APP_PASSWORD, ""))
    should_email = tk.IntVar()  # Should send email notification?

    tk.Label(window, text="Program Settings",
             font="Helvetica 12 bold").grid(column=2, row=2, pady=10)
    tk.Checkbutton(window, text="Send Email Notification",
                   variable=should_email).grid(column=1, row=3)
    tk.Label(window, text="Notification Generator Email").grid(column=1, row=4, padx=10, pady=5)
    tk.Label(window, text="Notification Receiver Email").grid(column=2, row=4, padx=10, pady=5)
    tk.Entry(window, textvariable=sender, width=25).grid(column=1, row=5, padx=10, pady=5)
    tk.Entry(window, textvariable=receiver, width=25).grid(column=2, row=5, padx=10, pady=5)
    tk.Label(window, text="Generator Email App Password").grid(column=1, row=6, padx=10, pady=5)
    tk.Entry(window, show="*", textvariable=app_password,
             width=25).grid(column=1, row=7, padx=10, pady=5)

    tk.Label(window, text="Main Functions",
             font="Helvetica 12 bold").grid(column=2, row=8, pady=10)
    tk.Button(window, text="Upload Image", command=upload_image).grid(
        column=1, row=9, padx=5, pady=10)
    tk.Button(window, text="Run Program", command=run_program).grid(
        column=2, row=9, padx=5, pady=10)
    tk.Button(window, text="Exit", command=window.quit).grid(column=3, row=9, padx=5, pady=10)
    window.protocol("WM_DELETE_WINDOW", window.quit)
    window.mainloop()

    settings = {
        "sender": sender.get().strip(),
        "receiver": receiver.get().strip(),
        "app_password": app_password.get(),
        "should_email": should_email.get() == 1,
    }
    window.destroy()
    return settings if result["run"] else None


def watch(source=0, should_email=False, sender="", receiver="", app_password="",
          show=True, max_frames=None, recognizer=None, send_email=send_alert_email,
          known_faces_dir=KNOWN_FACES_DIR):
    """Watch the camera (or a video file) until q is pressed or the video ends.

    Returns (frames_read, alerts_printed, emails_sent).
    """
    recognizer = recognizer or FaceRecognizer()
    # Known faces are read here, when watching starts, so pictures uploaded in
    # the settings window are used straight away.
    known_names, known_encodings = recognizer.load_known_faces(known_faces_dir)
    print("Known faces: " + (", ".join(known_names) if known_names else "(none)"))

    video_capture = cv2.VideoCapture(source)
    if not video_capture.isOpened():
        raise RuntimeError("Could not open the camera or video: " + str(source))

    throttle = AlertThrottle()
    faces = []
    face_names = []
    process_this_frame = True
    frames_read = alerts = emails_sent = 0
    try:
        while max_frames is None or frames_read < max_frames:
            # Grab a single frame of video
            ret, frame = video_capture.read()
            if not ret or frame is None:
                print("No more frames from the camera or video, stopping")
                break
            frames_read += 1

            # Only process every other frame of video to save time
            if process_this_frame:
                faces = recognizer.find_faces(frame)
                face_names = [recognizer.identify(encoding, known_names, known_encodings)[0]
                              for _, encoding in faces]
                if "Unknown" in face_names:
                    print("ALERT!! UNKNOWN FACE FOUND!")
                    alerts += 1
                    if should_email and throttle.ready():
                        throttle.mark_sent()  # Update last email sent time
                        try:
                            send_email(sender, app_password, receiver)
                            emails_sent += 1
                            print("Alert email sent to " + receiver)
                        except (smtplib.SMTPException, OSError) as error:
                            # Keep watching even if the email could not be sent.
                            print("Could not send alert email: " + str(error))
                elif face_names:
                    print("Ignoring alert as known face is in picture")
            process_this_frame = not process_this_frame

            if show:
                for (box, _), name in zip(faces, face_names):
                    left, top, right, bottom = box
                    # Draw a box around the face
                    cv2.rectangle(frame, (left, top), (right, bottom), (0, 0, 255), 2)
                    # Draw a label with a name below the face
                    cv2.rectangle(frame, (left, bottom - 35), (right, bottom),
                                  (0, 0, 255), cv2.FILLED)
                    cv2.putText(frame, name, (left + 6, bottom - 6),
                                cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 1)
                cv2.imshow("Video", frame)
                # Hit 'q' on the keyboard to quit!
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        # Release handle to the webcam
        video_capture.release()
        if show:
            cv2.destroyAllWindows()
    return frames_read, alerts, emails_sent


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Email an alert when the camera sees an unknown face.")
    parser.add_argument("--source", default="0",
                        help="camera number (default 0) or path to a video file")
    args = parser.parse_args(argv)
    source = int(args.source) if args.source.isdigit() else args.source

    settings = open_settings_window()
    if settings is None:
        return 0
    if settings["should_email"] and not (
            settings["sender"] and settings["receiver"] and settings["app_password"]):
        print("Email settings are incomplete, running without email notifications")
        settings["should_email"] = False
    try:
        watch(source=source, **settings)
    except RuntimeError as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
