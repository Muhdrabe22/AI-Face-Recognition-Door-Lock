# 🔒 AI Face Recognition Door Lock
**GreenWeb Studio — Full Stack System**

A production-ready face recognition door lock system built with Python, Flask, OpenCV, and `face_recognition`. Designed for Raspberry Pi deployment with real GPIO relay control.

---

## 📁 Project Structure

```
face_lock/
├── app.py                    # Flask web server (main backend)
├── standalone_recognize.py   # Run recognition without browser
├── register_face.py          # Register faces from terminal
├── requirements.txt          # Python dependencies
├── facelock.service          # Systemd service (auto-start on boot)
├── face_data/                # Stored encodings + user profiles
│   ├── encodings.pkl         # Face encoding database
│   ├── USR-001.json          # User profile JSON
│   └── USR-001.jpg           # Captured face image
├── logs/
│   └── access.log            # All access events
└── templates/
    ├── index.html            # Public door lock UI
    ├── login.html            # Admin login page
    └── admin.html            # Admin dashboard
```

---

## ⚙️ Hardware Requirements

| Component | Details |
|---|---|
| Raspberry Pi | 4B (recommended) or 3B+ |
| Camera | Pi Camera Module v2 or USB webcam |
| Relay Module | 5V single-channel relay |
| Door Lock | 12V electric strike or solenoid lock |
| Power Supply | 5V 3A for Pi + 12V for lock |

### Wiring Diagram

```
Pi GPIO Pin 17 ──► Relay IN
Pi 5V          ──► Relay VCC
Pi GND         ──► Relay GND

Relay COM      ──► 12V Power (+)
Relay NO       ──► Door Lock (+)
Door Lock (-)  ──► 12V Power (-)
```

> ⚠️ Use a flyback diode across the lock coil to protect the relay.

---

## 🚀 Installation — Raspberry Pi

### Step 1: Update system

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-pip python3-venv cmake build-essential \
    libopenblas-dev liblapack-dev libx11-dev libgtk-3-dev \
    libboost-python-dev python3-opencv
```

### Step 2: Enable Camera

```bash
sudo raspi-config
# → Interface Options → Camera → Enable
# Reboot after
```

### Step 3: Create virtual environment

```bash
cd ~
git clone <your-repo> face_lock   # or copy project files
cd face_lock
python3 -m venv venv
source venv/bin/activate
```

### Step 4: Install Python dependencies

```bash
# dlib takes 10–20 minutes to compile on Pi — be patient!
pip install --upgrade pip
pip install cmake
pip install dlib
pip install face-recognition
pip install flask opencv-python numpy pillow RPi.GPIO python-dotenv
```

> 💡 **Tip:** On Pi 4 with 4GB RAM, add `export MAKEFLAGS="-j4"` before installing dlib to use all 4 cores.

### Step 5: Configure environment

```bash
cp .env.example .env    # or set manually:
export ADMIN_PASSWORD="your-secure-password"
export SECRET_KEY="your-random-secret-key"
```

### Step 6: Register your first face

```bash
source venv/bin/activate
python register_face.py
```

Follow the prompts — position your face in front of the camera and press SPACE.

### Step 7: Run the system

**Option A — Web UI mode (Flask):**
```bash
python app.py
# Visit http://<pi-ip>:5000 from any device on your network
# Admin panel: http://<pi-ip>:5000/admin  (password: admin123)
```

**Option B — Standalone mode (no browser needed):**
```bash
python standalone_recognize.py
```

---

## 🔁 Auto-Start on Boot (Systemd)

```bash
# Copy service file
sudo cp facelock.service /etc/systemd/system/

# Edit paths if needed
sudo nano /etc/systemd/system/facelock.service

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable facelock
sudo systemctl start facelock

# Check status
sudo systemctl status facelock

# View logs
journalctl -u facelock -f
```

---

## 🖥️ Web Interface

### Public Door (/) 
- Live webcam feed from browser
- Real-time face recognition via API
- Visual access granted/denied feedback

### Admin Panel (/admin)
- Register new users (webcam capture)
- View all registered faces
- Manual door lock/unlock
- Real-time access logs
- System status (GPIO, face lib)

**Default admin password:** `admin123`  
⚠️ Change via `ADMIN_PASSWORD` environment variable before deployment!

---

## 🎛️ Configuration

| Variable | Default | Description |
|---|---|---|
| `ADMIN_PASSWORD` | `admin123` | Admin panel password |
| `SECRET_KEY` | auto | Flask session key |
| `RELAY_PIN` | `17` | BCM GPIO pin for relay |
| `THRESHOLD` | `0.50` | Recognition sensitivity (lower = stricter) |
| `UNLOCK_SECONDS` | `5` | Door unlock duration |

To tune sensitivity, edit in `standalone_recognize.py` or `app.py`:
```python
THRESHOLD = 0.50  # 0.40 = very strict, 0.55 = more lenient
```

---

## 🔧 Troubleshooting

### Camera not detected
```bash
# Check USB cam
ls /dev/video*

# Check Pi cam
vcgencmd get_camera

# Test with OpenCV
python3 -c "import cv2; cap=cv2.VideoCapture(0); print(cap.isOpened())"
```

### face_recognition import error
```bash
# Reinstall dlib from source
pip uninstall dlib face-recognition
pip install cmake dlib face-recognition
```

### GPIO permission denied
```bash
sudo usermod -aG gpio $USER
# Log out and back in
```

### Running headless (no monitor)
Set `SHOW_WINDOW = False` in `standalone_recognize.py`, then run:
```bash
python standalone_recognize.py
```

### Slow recognition on Pi 3B+
- Use `model="hog"` (already set — do NOT use "cnn" on Pi, it's too slow)
- Increase `SCAN_INTERVAL` in standalone to `1.0` or `2.0`
- Resize frames to 320×240 for faster processing

---

## 🔐 Security Notes

1. Change `ADMIN_PASSWORD` before deploying
2. Run on a private LAN, not exposed to internet
3. Use HTTPS (nginx + certbot) if exposing externally
4. Set `debug=False` in `app.py` (already done)
5. Backup `face_data/encodings.pkl` — losing it means re-registering everyone

---

## 📊 Access Log Format

```
2024-11-15 08:32:11 | ACCESS_GRANTED | User: Mahammadu | Confidence: 91.3% |
2024-11-15 08:45:03 | ACCESS_DENIED  | User: Unknown   | Confidence: 43.2% |
2024-11-15 09:00:00 | MANUAL_UNLOCK  | User: Admin     | Confidence: None  |
```

---

## 🛠️ Built With

- **Flask** — Web framework
- **face_recognition** — Face detection & recognition (dlib-based)
- **OpenCV** — Camera feed & image processing
- **RPi.GPIO** — Relay control on Raspberry Pi
- **Tailwind-inspired CSS** — Dark cyber UI

---

**GreenWeb Studio** | Katsina, Nigeria
