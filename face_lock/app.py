"""
AI Face Recognition Door Lock System
Flask backend - Raspberry Pi Ready
Author: GreenWeb Studio
"""

import os
import cv2
import json
import base64
import pickle
import logging
import threading
import numpy as np
from datetime import datetime
from flask import Flask, render_template, request, jsonify, Response, redirect, url_for, session
from functools import wraps

# Try importing face_recognition (may need install on Pi)
try:
    import face_recognition
    FACE_RECOGNITION_AVAILABLE = True
except ImportError:
    FACE_RECOGNITION_AVAILABLE = False
    print("[WARNING] face_recognition not installed. Install with: pip install face-recognition")

# GPIO for Raspberry Pi (optional)
try:
    import RPi.GPIO as GPIO
    GPIO_AVAILABLE = True
    RELAY_PIN = 17  # BCM pin for door relay
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(RELAY_PIN, GPIO.OUT)
    GPIO.output(RELAY_PIN, GPIO.LOW)
except (ImportError, RuntimeError):
    GPIO_AVAILABLE = False
    print("[INFO] RPi.GPIO not available. Running in simulation mode.")


# ─── App Config ───────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "greenweb-face-lock-secret-2024")

FACE_DATA_DIR = "face_data"
ENCODINGS_FILE = "face_data/encodings.pkl"
LOG_FILE = "logs/access.log"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")  # Change this!

os.makedirs(FACE_DATA_DIR, exist_ok=True)
os.makedirs("logs", exist_ok=True)

logging.basicConfig(filename=LOG_FILE, level=logging.INFO,
                    format="%(asctime)s | %(message)s")

# ─── Global State ─────────────────────────────────────────────────────────────
known_face_encodings = []
known_face_names = []
known_face_ids = []
camera = None
camera_lock = threading.Lock()
door_status = {"locked": True, "last_action": None, "last_user": None}
recognition_active = False


# ─── Helpers ──────────────────────────────────────────────────────────────────
def load_encodings():
    global known_face_encodings, known_face_names, known_face_ids
    if os.path.exists(ENCODINGS_FILE):
        with open(ENCODINGS_FILE, "rb") as f:
            data = pickle.load(f)
            known_face_encodings = data.get("encodings", [])
            known_face_names = data.get("names", [])
            known_face_ids = data.get("ids", [])
    print(f"[INFO] Loaded {len(known_face_names)} known faces.")


def save_encodings():
    with open(ENCODINGS_FILE, "wb") as f:
        pickle.dump({
            "encodings": known_face_encodings,
            "names": known_face_names,
            "ids": known_face_ids
        }, f)


def log_event(event_type, name, confidence=None, extra=""):
    msg = f"{event_type} | User: {name} | Confidence: {confidence} | {extra}"
    logging.info(msg)
    print(f"[LOG] {msg}")


def get_access_logs(limit=50):
    logs = []
    if not os.path.exists(LOG_FILE):
        return logs
    with open(LOG_FILE, "r") as f:
        lines = f.readlines()
    for line in reversed(lines[-limit:]):
        line = line.strip()
        if line:
            logs.append(line)
    return logs


def unlock_door(duration=5):
    """Unlock door relay for `duration` seconds."""
    global door_status
    door_status["locked"] = False
    if GPIO_AVAILABLE:
        GPIO.output(RELAY_PIN, GPIO.HIGH)

    def relock():
        import time
        time.sleep(duration)
        door_status["locked"] = True
        if GPIO_AVAILABLE:
            GPIO.output(RELAY_PIN, GPIO.LOW)

    threading.Thread(target=relock, daemon=True).start()


def get_camera():
    global camera
    if camera is None or not camera.isOpened():
        camera = cv2.VideoCapture(0)
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    return camera


def release_camera():
    global camera
    if camera and camera.isOpened():
        camera.release()
        camera = None


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated


def get_registered_users():
    users = []
    if os.path.exists(FACE_DATA_DIR):
        for fname in os.listdir(FACE_DATA_DIR):
            if fname.endswith(".json"):
                with open(os.path.join(FACE_DATA_DIR, fname)) as f:
                    users.append(json.load(f))
    return users


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Public door lock interface."""
    return render_template("index.html", gpio=GPIO_AVAILABLE)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        error = "Invalid password"
    return render_template("login.html", error=error)


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    users = get_registered_users()
    logs = get_access_logs(30)
    return render_template("admin.html", users=users, logs=logs,
                           door=door_status, gpio=GPIO_AVAILABLE,
                           face_lib=FACE_RECOGNITION_AVAILABLE)


# ─── API: Face Recognition ────────────────────────────────────────────────────

@app.route("/api/recognize", methods=["POST"])
def api_recognize():
    """Receive a base64 image frame and attempt face recognition."""
    if not FACE_RECOGNITION_AVAILABLE:
        return jsonify({"status": "error", "message": "face_recognition library not installed"}), 500

    data = request.get_json()
    if not data or "image" not in data:
        return jsonify({"status": "error", "message": "No image provided"}), 400

    try:
        # Decode base64 image
        img_data = base64.b64decode(data["image"].split(",")[-1])
        np_arr = np.frombuffer(img_data, np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # Detect faces
        face_locations = face_recognition.face_locations(rgb_frame, model="hog")
        face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)

        if not face_encodings:
            return jsonify({"status": "no_face", "message": "No face detected"})

        results = []
        for face_encoding, face_location in zip(face_encodings, face_locations):
            name = "Unknown"
            confidence = 0.0
            matched = False

            if known_face_encodings:
                distances = face_recognition.face_distance(known_face_encodings, face_encoding)
                best_idx = np.argmin(distances)
                best_distance = distances[best_idx]
                confidence = round((1 - best_distance) * 100, 1)

                if best_distance < 0.5:  # Threshold — tune for your use case
                    name = known_face_names[best_idx]
                    matched = True

            top, right, bottom, left = face_location
            results.append({
                "name": name,
                "confidence": confidence,
                "matched": matched,
                "bbox": {"top": top, "right": right, "bottom": bottom, "left": left}
            })

            if matched:
                log_event("ACCESS_GRANTED", name, confidence)
                unlock_door(duration=5)
                door_status["last_user"] = name
                door_status["last_action"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            else:
                log_event("ACCESS_DENIED", "Unknown", confidence)

        return jsonify({
            "status": "ok",
            "faces": results,
            "door_unlocked": any(r["matched"] for r in results)
        })

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ─── API: Register Face ───────────────────────────────────────────────────────

@app.route("/api/register", methods=["POST"])
@admin_required
def api_register():
    """Register a new user face from base64 image."""
    if not FACE_RECOGNITION_AVAILABLE:
        return jsonify({"status": "error", "message": "face_recognition not installed"}), 500

    data = request.get_json()
    name = data.get("name", "").strip()
    user_id = data.get("user_id", "").strip()
    image_b64 = data.get("image", "")

    if not name or not user_id or not image_b64:
        return jsonify({"status": "error", "message": "Name, ID, and image are required"}), 400

    try:
        img_data = base64.b64decode(image_b64.split(",")[-1])
        np_arr = np.frombuffer(img_data, np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        face_locations = face_recognition.face_locations(rgb_frame)
        if not face_locations:
            return jsonify({"status": "error", "message": "No face found in image"}), 400

        encoding = face_recognition.face_encodings(rgb_frame, face_locations)[0]

        # Save encoding
        known_face_encodings.append(encoding)
        known_face_names.append(name)
        known_face_ids.append(user_id)
        save_encodings()

        # Save user profile
        user_profile = {
            "id": user_id,
            "name": name,
            "registered_at": datetime.now().isoformat(),
            "active": True
        }
        with open(os.path.join(FACE_DATA_DIR, f"{user_id}.json"), "w") as f:
            json.dump(user_profile, f, indent=2)

        # Save face image thumbnail
        img_path = os.path.join(FACE_DATA_DIR, f"{user_id}.jpg")
        cv2.imwrite(img_path, frame)

        log_event("REGISTERED", name, extra=f"ID={user_id}")
        return jsonify({"status": "ok", "message": f"{name} registered successfully"})

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ─── API: Delete User ─────────────────────────────────────────────────────────

@app.route("/api/delete_user/<user_id>", methods=["DELETE"])
@admin_required
def api_delete_user(user_id):
    global known_face_encodings, known_face_names, known_face_ids
    if user_id not in known_face_ids:
        return jsonify({"status": "error", "message": "User not found"}), 404

    idx = known_face_ids.index(user_id)
    name = known_face_names[idx]
    known_face_encodings.pop(idx)
    known_face_names.pop(idx)
    known_face_ids.pop(idx)
    save_encodings()

    for ext in [".json", ".jpg"]:
        path = os.path.join(FACE_DATA_DIR, f"{user_id}{ext}")
        if os.path.exists(path):
            os.remove(path)

    log_event("DELETED", name, extra=f"ID={user_id}")
    return jsonify({"status": "ok", "message": f"{name} removed"})


# ─── API: Manual Door Control ─────────────────────────────────────────────────

@app.route("/api/door/<action>", methods=["POST"])
@admin_required
def api_door_control(action):
    if action == "unlock":
        unlock_door(duration=10)
        log_event("MANUAL_UNLOCK", "Admin")
        return jsonify({"status": "ok", "message": "Door unlocked for 10 seconds"})
    elif action == "lock":
        door_status["locked"] = True
        if GPIO_AVAILABLE:
            GPIO.output(RELAY_PIN, GPIO.LOW)
        log_event("MANUAL_LOCK", "Admin")
        return jsonify({"status": "ok", "message": "Door locked"})
    return jsonify({"status": "error", "message": "Unknown action"}), 400


# ─── API: Status ──────────────────────────────────────────────────────────────

@app.route("/api/status")
def api_status():
    return jsonify({
        "door_locked": door_status["locked"],
        "last_user": door_status["last_user"],
        "last_action": door_status["last_action"],
        "known_faces": len(known_face_names),
        "gpio_available": GPIO_AVAILABLE,
        "face_lib_available": FACE_RECOGNITION_AVAILABLE
    })


@app.route("/api/logs")
@admin_required
def api_logs():
    return jsonify({"logs": get_access_logs(100)})


# ─── Video Feed (Pi Camera / USB Cam) ────────────────────────────────────────

def gen_frames():
    cap = get_camera()
    while True:
        with camera_lock:
            success, frame = cap.read()
        if not success:
            break
        _, buffer = cv2.imencode(".jpg", frame)
        frame_bytes = buffer.tobytes()
        yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n")


@app.route("/video_feed")
def video_feed():
    return Response(gen_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    load_encodings()
    print("=" * 50)
    print("  AI Face Lock — GreenWeb Studio")
    print(f"  GPIO: {'Active' if GPIO_AVAILABLE else 'Simulation'}")
    print(f"  Face Lib: {'Ready' if FACE_RECOGNITION_AVAILABLE else 'NOT INSTALLED'}")
    print(f"  Known Faces: {len(known_face_names)}")
    print("  Running on http://0.0.0.0:5000")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
