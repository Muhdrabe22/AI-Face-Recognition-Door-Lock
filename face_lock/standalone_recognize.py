"""
standalone_recognize.py
Run face recognition directly from terminal / on Pi boot without Flask.
Usage: python standalone_recognize.py
"""

import cv2
import pickle
import numpy as np
import os
import time
from datetime import datetime

try:
    import face_recognition
except ImportError:
    print("[ERROR] face_recognition not installed.")
    print("  Run: pip install face-recognition")
    exit(1)

try:
    import RPi.GPIO as GPIO
    GPIO_AVAILABLE = True
    RELAY_PIN = 17
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(RELAY_PIN, GPIO.OUT)
    GPIO.output(RELAY_PIN, GPIO.LOW)
    print("[GPIO] Relay ready on pin 17")
except (ImportError, RuntimeError):
    GPIO_AVAILABLE = False
    print("[INFO] GPIO not available — simulation mode")

ENCODINGS_FILE = "face_data/encodings.pkl"
LOG_FILE = "logs/access.log"
THRESHOLD = 0.50           # Lower = stricter (0.4–0.55 is good)
UNLOCK_SECONDS = 5
SCAN_INTERVAL = 0.5        # Seconds between recognition attempts
SHOW_WINDOW = True         # Set False for headless Pi (no monitor)

os.makedirs("logs", exist_ok=True)


def load_encodings():
    if not os.path.exists(ENCODINGS_FILE):
        print("[WARN] No encodings found. Register faces via the web admin first.")
        return [], [], []
    with open(ENCODINGS_FILE, "rb") as f:
        data = pickle.load(f)
    names = data.get("names", [])
    print(f"[INFO] Loaded {len(names)} known face(s): {', '.join(names)}")
    return data.get("encodings", []), names, data.get("ids", [])


def log_event(event, name, confidence=""):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{ts} | {event} | User: {name} | Confidence: {confidence}\n"
    with open(LOG_FILE, "a") as f:
        f.write(line)
    print(f"[LOG] {line.strip()}")


def unlock_door():
    print("[DOOR] >>> UNLOCKING <<<")
    if GPIO_AVAILABLE:
        GPIO.output(RELAY_PIN, GPIO.HIGH)
    time.sleep(UNLOCK_SECONDS)
    print("[DOOR] Relocking...")
    if GPIO_AVAILABLE:
        GPIO.output(RELAY_PIN, GPIO.LOW)


def draw_label(frame, name, confidence, bbox, matched):
    top, right, bottom, left = bbox
    color = (0, 255, 136) if matched else (0, 34, 255)
    cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
    label = f"{name}  {confidence:.1f}%"
    cv2.rectangle(frame, (left, top - 28), (right, top), color, -1)
    cv2.putText(frame, label, (left + 6, top - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
    return frame


def main():
    encodings, names, ids = load_encodings()

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    if not cap.isOpened():
        print("[ERROR] Cannot open camera. Check connection.")
        return

    print("\n" + "="*50)
    print("  FaceLock Standalone — GreenWeb Studio")
    print("  Press Q to quit")
    print("="*50 + "\n")

    last_scan = 0
    last_result = {}
    unlock_thread = None

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[ERROR] Frame read failed")
            break

        now = time.time()

        if now - last_scan >= SCAN_INTERVAL:
            last_scan = now
            small = cv2.resize(frame, (0, 0), fx=0.5, fy=0.5)
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)

            face_locs = face_recognition.face_locations(rgb, model="hog")
            face_encs = face_recognition.face_encodings(rgb, face_locs)

            last_result = {"faces": []}

            for enc, loc in zip(face_encs, face_locs):
                top, right, bottom, left = [v * 2 for v in loc]  # Scale back up
                name = "Unknown"
                confidence = 0.0
                matched = False

                if encodings:
                    distances = face_recognition.face_distance(encodings, enc)
                    best_idx = int(np.argmin(distances))
                    best_dist = distances[best_idx]
                    confidence = (1 - best_dist) * 100

                    if best_dist < THRESHOLD:
                        name = names[best_idx]
                        matched = True
                        log_event("ACCESS_GRANTED", name, f"{confidence:.1f}%")

                        if unlock_thread is None or not unlock_thread.is_alive():
                            import threading
                            unlock_thread = threading.Thread(target=unlock_door, daemon=True)
                            unlock_thread.start()
                    else:
                        log_event("ACCESS_DENIED", "Unknown", f"{confidence:.1f}%")

                last_result["faces"].append({
                    "name": name, "confidence": confidence,
                    "matched": matched,
                    "bbox": (top, right, bottom, left)
                })

        # Draw results
        if SHOW_WINDOW:
            display = frame.copy()
            for face in last_result.get("faces", []):
                display = draw_label(
                    display, face["name"], face["confidence"],
                    face["bbox"], face["matched"]
                )

            # HUD
            status_color = (0, 255, 136) if any(f["matched"] for f in last_result.get("faces", [])) else (0, 100, 200)
            cv2.putText(display, "FACELOCK v1.0", (10, 26),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, status_color, 2)
            cv2.putText(display, datetime.now().strftime("%H:%M:%S"), (10, 52),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (100, 180, 200), 1)

            cv2.imshow("FaceLock — GreenWeb Studio", display)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    if GPIO_AVAILABLE:
        GPIO.cleanup()
    print("[INFO] System shut down cleanly.")


if __name__ == "__main__":
    main()
