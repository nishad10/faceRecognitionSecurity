# faceRecognitionSecurity

A small desktop program that watches a camera and tells you when it sees a face it does not know.

- You give it pictures of the people you know (the `known_faces` folder).
- It reads the webcam and looks for faces in the video.
- A face that matches one of your pictures gets that person's name under it.
- A face that matches nobody is labelled `Unknown`, and the program can email you an alert.

Demo video of the program: https://www.youtube.com/watch?v=ikXQcRfVvYs (the video is set to private on YouTube at the moment, so it may not play for you). The screenshots further down show the same steps.

This was a class project. The original write-up is in [documents/FinalProjectReport.pdf](./documents/FinalProjectReport.pdf). The demo video, the report and the screenshots below were made with the first version of the program (see [What changed since the first version](#what-changed-since-the-first-version)).

There is no hosted live preview: the program needs a camera and a desktop window, so it only runs on your own computer.

## How it works

1. **Find faces.** Each video frame goes through YuNet, a small face detector that comes from the [OpenCV model zoo](https://github.com/opencv/opencv_zoo). It returns a box around every face.
2. **Turn each face into numbers.** Every face found is cropped, straightened and passed to SFace (also from the OpenCV model zoo), which gives back a list of 128 numbers called an encoding. Pictures of the same person give similar encodings.
3. **Compare with the people you know.** When you press `Run Program`, the pictures in `known_faces` are encoded the same way. Each face from the camera is compared with each known face using cosine similarity (1.0 means identical, around 0 means unrelated).
4. **Decide.** If the best similarity is `0.363` or higher (the cut-off OpenCV suggests for SFace), the face gets that person's name. Otherwise it is `Unknown`. You can change this with `MATCH_THRESHOLD` in `recognizer.py`.
5. **Alert.** If any face in the frame is `Unknown`, the program prints `ALERT!! UNKNOWN FACE FOUND!` and, if you turned email on, sends an alert email. After one email it waits 30 seconds before sending another, so you are not spammed while someone stands in front of the camera. You can change this with `ALERT_INTERVAL_SECONDS` in `camera_security.py`.

To save time only every other frame is checked, and faces are looked for on a copy of the frame shrunk to at most 640 pixels wide or tall.

Files:

| File | What is in it |
| --- | --- |
| `camera_security.py` | The window, the camera loop and the alert email |
| `recognizer.py` | Finding faces, encoding them and comparing them. Can also be run on its own on a picture |
| `known_faces/` | Pictures of people you know. The file name is the person's name |
| `unknown_faces/` | Sample pictures for trying things out |
| `tests/` | Tests that run without a camera or an email account |
| `documents/` | Screenshots and the project report |

## Installation

You need Python 3 (tested with Python 3.12).

```
git clone https://github.com/nishad10/faceRecognitionSecurity.git
cd faceRecognitionSecurity
pip install -r requirements.txt
```

That installs `opencv-python` and `numpy`. Use `pip3` or `python3 -m pip` instead of `pip` if that is what you have set up.

The window uses `tkinter`, which comes with Python on Windows and macOS. On some Linux systems it is a separate package (for example `sudo apt install python3-tk`).

The first time you run the program it downloads the two model files (about 39 MB together) from the OpenCV model zoo into a `models` folder and checks their checksums. After that it works offline.

## Example: try it on the sample pictures

You can check a picture against `known_faces` without a camera:

```
python recognizer.py unknown_faces/obama.jpg unknown_faces/biden.jpg
```

Output from a real run:

```
Known faces: biden, obama
unknown_faces/obama.jpg: 1 face(s) found
  face at (369, 90, 612, 421) -> obama  (similarity: biden 0.095, obama 1.000)
unknown_faces/biden.jpg: 1 face(s) found
  face at (425, 174, 715, 577) -> biden  (similarity: biden 1.000, obama 0.095)
```

The similarity is exactly 1.000 here because the sample pictures in `unknown_faces` are the same files as the ones in `known_faces`. The tests also compare changed copies of those pictures (mirrored, half size, darker, blurred). In a real run those still matched the right person with a similarity between 0.92 and 0.99, and stayed below 0.17 against the other person.

If `obama.jpg` is taken out of `known_faces` and the same picture is checked again, nobody reaches the cut-off of 0.363, so the face is unknown (this is the case that triggers an alert):

```
Known faces: biden
unknown_faces/obama.jpg: 1 face(s) found
  face at (369, 90, 612, 421) -> Unknown  (similarity: biden 0.095)
```

To run the tests:

```
python -m unittest discover -s tests -v
```

They cover the matching above, adding a new known face, the 30 second wait between emails, and the camera loop running on a short video built from a sample picture. No email is sent by the tests.

## Program Instructions Runtime

Start the program:

```
python camera_security.py
```

To use a different camera or a recorded video instead of the default webcam: `python camera_security.py --source 1` or `python camera_security.py --source myvideo.mp4`.

### When you run the program this is what you should see.

![MainView](./documents/mainview.png)

You need to add your picture to known faces or the program wont recognize you. Also we need to setup Email settings if we want to receive email notifications.

### Setup email

Tick `Send Email Notification`, then fill in the Gmail address that sends the alert, the address that should receive it, and an **app password** for the sending account.

![Settings](./documents/settings.png)

**!!EMAIL IMPORTANT!!**

The first version of this program asked you to turn on "less secure apps" in the Gmail account. That no longer works: Google has stopped letting apps sign in with only your username and normal password ([Google's page on less secure apps](https://support.google.com/accounts/answer/6010255?hl=en)).

Use an app password instead. It is a 16 character code that Google creates for one app:

1. Turn on 2-Step Verification for the Google account that will send the alerts. App passwords are only available with it turned on.
2. Create an app password by following [Sign in with app passwords](https://support.google.com/accounts/answer/185833).
3. Type that code into the password box in the program instead of your normal password.

Google says app passwords are not recommended in general and they are not available on every account (for example work or school accounts, or accounts with Advanced Protection). A separate Gmail account used only for sending these alerts is a good idea.

The password is only kept in memory while the program runs. It is not written to any file. If you do not want to type the settings every time, set these environment variables before starting the program and the boxes are filled in for you:

```
CAMERA_SECURITY_SENDER=sender@example.com
CAMERA_SECURITY_RECEIVER=receiver@example.com
CAMERA_SECURITY_APP_PASSWORD=your-app-password
```

If the email can not be sent (wrong password, no internet), the program prints the error and keeps watching.

**!!EMAIL IMPORTANT!!**

### Upload your image to known faces

Click the upload image button and then choose a picture (`.jpg`, `.jpeg` or `.png`) to upload. After that give that picture a name!

![Upload1](./documents/upload1.png)

![Upload2](./documents/upload2.png)

The picture is copied into `known_faces` under that name and shows up in the list straight away. It is used as soon as you press `Run Program`, no restart needed. You can also just drop pictures into the `known_faces` folder yourself.

Use a clear picture with one face in it. If a picture has several faces the biggest one is used, and a picture with no face in it is skipped.

### Run the program

Now that we have everything setup we can click `Run Program` button to run the actual program. If there is an unknown face on screen you get one email straight away and then at most one every 30 seconds while it stays there. Your face should be recognized with your name, or else `Unknown` will be shown below the face.

Press `q` in the video window to stop.

![Upload1](./documents/finalview.png)

## What changed since the first version

The screenshots and the demo video are from the first version (2020). The program does the same thing today, with these changes:

- **Face library.** The first version used the [face_recognition](https://github.com/ageitgey/face_recognition) library, which is built on dlib. It has not had a release since 2020, needs cmake and a C++ compiler to install dlib, and with current dlib and numpy versions the camera loop of the first version crashed as soon as a face came into view. The program now uses the YuNet and SFace models that work with plain OpenCV, so `opencv-python` and `numpy` are the only packages to install. Because the models are different, a match is now "cosine similarity of 0.363 or more" instead of "distance of 0.6 or less".
- **Email.** App password instead of "less secure apps" (see above). The password box is now labelled `Generator Email App Password`. The first email is sent as soon as an unknown face is seen instead of only after the first 30 seconds, and a failed email no longer stops the program.
- **Uploading a face.** A new picture is used without restarting the program. The picture you choose is copied instead of moved, so the original stays where it was, and cancelling the dialog no longer causes an error.
- Names are shown without the file extension (`obama` instead of `obama.jpg`).
- Closing the settings window with the X now exits instead of starting the camera, and a missing camera gives a clear message instead of a crash.

## License

See [LICENSE](./LICENSE).
