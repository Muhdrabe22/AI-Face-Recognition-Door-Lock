"""
register_face.py
Register a face directly from the terminal (no browser needed).
Usage: python register_face.py
"""

import cv2
import pickle
import os
import json
from datetime import datetime

try:
    import face_recognition
except ImportError:
    print("[ERROR] face_recognition not installed. Run: pip install face-recognition")
    exit(1)

FACE_DATA_DIR = "face_data"
ENCODINGS_FILE = "face_data/encodings.pkl"
os.makedirs(FACE_DATA_DIR, exist_ok=True)


def load_encodings():
    if os.path.exists(ENCODINGS_FILE):
        with open(ENCODINGS_FILE, "rb") as f:
            return pickle.load(f)
    return {"encodings": [], "names": [], "ids": []}


def save_encodings(data):
    with open(ENCODINGS_FILE, "wb") as f:
        pickle.dump(data, f)


def main():
    print("\n" + "="*50)
    print("  FaceLock — Face Registration Tool")
    print("  GreenWeb Studio")
    print("="*50)

    name = input("\nEnter full name: ").strip()
    user_id = input("Enter user ID (e.g. USR-001): ").strip()

    if not name or not user_id:
        print("[ERROR] Name and ID are required.")
        return

    data = load_encodings()

    if user_id in data["ids"]:
        print(f"[WARN] User ID '{user_id}' already registered.")
        overwrite = input("Overwrite? (y/n): ").lower()
        if overwrite != "y":
            return
        idx = data["ids"].index(user_id)
        data["encodings"].pop(idx)
        data["names"].pop(idx)
        data["ids"].pop(idx)

    print(f"\n[INFO] Opening camera for {name}...")
    print("[INFO] Position face in frame → Press SPACE to capture → Q to cancel\n")

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    captured_frame = None

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[ERROR] Camera read failed.")
            break

        display = frame.copy()
        cv2.putText(display, f"Registering: {name}", (10, 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 212, 255), 2)
        cv2.putText(display, "SPACE = Capture  |  Q = Cancel", (10, 56),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 180), 1)

        # Live face detection preview
        small = cv2.resize(frame, (0, 0), fx=0.5, fy=0.5)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        locs = face_recognition.face_locations(rgb, model="hog")
        for (top, right, bottom, left) in locs:
            t, r, b, l = top*2, right*2, bottom*2, left*2
            cv2.rectangle(display, (l, t), (r, b), (0, 255, 136), 2)

        face_count = len(locs)
        status = f"Faces detected: {face_count}"
        color = (0, 255, 136) if face_count == 1 else (0, 80, 255)
        cv2.putText(display, status, (10, 460),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        cv2.imshow("FaceLock — Registration", display)
        key = cv2.waitKey(1) & 0xFF

        if key == ord(" "):  # Space to capture
            if face_count == 0:
                print("[WARN] No face detected. Try again.")
                continue
            if face_count > 1:
                print("[WARN] Multiple faces detected. Ensure only one face is visible.")
                continue
            captured_frame = frame.copy()
            print("[OK] Frame captured!")
            break
        elif key == ord("q"):
            print("[INFO] Registration cancelled.")
            cap.release()
            cv2.destroyAllWindows()
            return

    cap.release()
    cv2.destroyAllWindows()

    if captured_frame is None:
        return

    print("[INFO] Processing face encoding...")
    rgb_frame = cv2.cvtColor(captured_frame, cv2.COLOR_BGR2RGB)
    locs = face_recognition.face_locations(rgb_frame)
    encs = face_recognition.face_encodings(rgb_frame, locs)

    if not encs:
        print("[ERROR] Could not encode face. Try again with better lighting.")
        return

    encoding = encs[0]
    data["encodings"].append(encoding)
    data["names"].append(name)
    data["ids"].append(user_id)
    save_encodings(data)

    # Save profile JSON
    profile = {
        "id": user_id,
        "name": name,
        "registered_at": datetime.now().isoformat(),
        "active": True
    }
    with open(os.path.join(FACE_DATA_DIR, f"{user_id}.json"), "w") as f:
        json.dump(profile, f, indent=2)

    # Save image
    img_path = os.path.join(FACE_DATA_DIR, f"{user_id}.jpg")
    cv2.imwrite(img_path, captured_frame)

    print(f"\n[SUCCESS] {name} (ID: {user_id}) registered successfully!")
    print(f"  Image saved: {img_path}")
    print(f"  Total registered: {len(data['names'])}")

    # List all registered users
    print("\nAll registered users:")
    for n, uid in zip(data["names"], data["ids"]):
        marker = " ← (just added)" if uid == user_id else ""
        print(f"  • {n} [{uid}]{marker}")


if __name__ == "__main__":
    main()
