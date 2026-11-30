import cv2
import numpy as np
import sqlite3
import os
from datetime import datetime
from ultralytics import YOLO
import json
import time
from dotenv import load_dotenv
from supabase import create_client
from pathlib import Path


# Connect to Supabase
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Supabase credentials not found. Check your .env file.")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
print("Supabase connected successfully!")


print("Loading IBVAP AI Model...")
print("========== IBVAP DEBUG TEST ==========")
print("MAIN FILE:", os.path.abspath(__file__))

STATUS_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "monitoring_status.json"
)
print("MAIN STATUS FILE LOCATION:", STATUS_FILE)

last_cloud_status = None
last_cloud_update = 0


def update_status(status):
    global last_cloud_status, last_cloud_update

    data = {
        "status": status,
        "last_heartbeat": time.time()
    }

    with open(STATUS_FILE, "w") as file:
        json.dump(data, file)

    print(f"LOCAL STATUS: {status}")

    current_time = time.time()

    if status != last_cloud_status or current_time - last_cloud_update >= 10:
        try:
            supabase.table("monitoring_status").upsert({
                "id": 1,
                "status": status,
                "last_heartbeat": datetime.now().astimezone().isoformat()
            }, on_conflict="id").execute()

            print(f"CLOUD STATUS UPDATED: {status}")
            last_cloud_status = status
            last_cloud_update = current_time

        except Exception as e:
            print("STATUS SYNC ERROR:", e)


model = YOLO("yolov8n.pt")

print("\n===== IBVAP VIDEO SOURCE =====")
print("1. Prerecorded CCTV Videos")
print("2. Live Webcam")

choice = input("Select video source (1/2): ")

if choice == "1":
    VIDEO_DIR = "videos"
    supported_formats = (".mp4", ".avi", ".mov", ".mkv")

    video_paths = sorted([
        os.path.join(VIDEO_DIR, file)
        for file in os.listdir(VIDEO_DIR)
        if file.lower().endswith(supported_formats)
        and file.lower() != "test_short.mp4"
    ])

    if not video_paths:
        print("No videos found!")
        raise SystemExit

elif choice == "2":
    video_paths = [0]

else:
    print("Invalid choice!")
    raise SystemExit

print(f"Total video sources found: {len(video_paths)}")

if not video_paths:
    print("No videos found in videos folder!")
    raise SystemExit

print(f"Total videos found: {len(video_paths)}")

os.makedirs("outputs", exist_ok=True)

conn = sqlite3.connect("ibvap.db")
cursor = conn.cursor()

# Upgrade an existing database without deleting previous alert records.
columns = [
    row[1] for row in cursor.execute("PRAGMA table_info(alerts)").fetchall()
]

if "severity" not in columns:
    cursor.execute("ALTER TABLE alerts ADD COLUMN severity TEXT")
    conn.commit()

print("Alert Database Connected Successfully!")


for video_path in video_paths:

    print("\n================================")
    print(f"Processing Video: {video_path}")
    print("================================")

    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        print(f"Error: Could not open {video_path}")
        continue

    print("Video opened successfully!")
    print("Restricted Zone Monitoring Started!")

    target_classes = [0, 2, 3, 5, 7]
    previous_inside = {}
    alerted_track_ids = set()

    try:
        while True:
            update_status("RUNNING")

            ret, frame = cap.read()
            if not ret:
                break

            # Resize first, then calculate the zone using resized dimensions.
            frame = cv2.resize(frame, (640, 360))
            height, width = frame.shape[:2]

            zone = np.array([
                (int(width * 0.55), int(height * 0.45)),
                (int(width * 0.95), int(height * 0.45)),
                (int(width * 0.95), int(height * 0.90)),
                (int(width * 0.55), int(height * 0.90))
            ], dtype=np.int32)

            results = model.track(
                frame,
                persist=True,
                tracker="bytetrack.yaml",
                classes=target_classes,
                conf=0.35,
                imgsz=416,
                verbose=False
            )

            annotated_frame = results[0].plot()

            # Draw restricted zone before displaying the frame.
            cv2.polylines(
                annotated_frame,
                [zone],
                True,
                (0, 0, 255),
                2
            )

            cv2.putText(
                annotated_frame,
                "RESTRICTED ZONE",
                (zone[0][0], zone[0][1] - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 0, 255),
                2
            )

            boxes = results[0].boxes

            if boxes is not None and boxes.id is not None:
                for box, track_id, cls in zip(
                    boxes.xyxy.cpu().numpy(),
                    boxes.id.int().cpu().tolist(),
                    boxes.cls.int().cpu().tolist()
                ):
                    x1, y1, x2, y2 = map(int, box)
                    center_x = int((x1 + x2) / 2)
                    bottom_y = y2

                    inside = cv2.pointPolygonTest(
                        zone,
                        (center_x, bottom_y),
                        False
                    )
                    is_inside = inside >= 0

                    # First observation is recorded; it is not treated as an entry.
                    if track_id not in previous_inside:
                        previous_inside[track_id] = is_inside
                        continue

                    was_inside = previous_inside[track_id]
                    previous_inside[track_id] = is_inside

                    # Alert only on an outside-to-inside transition.
                    
                    if is_inside and not was_inside:

                        object_name = model.names[cls]

                        # Prototype review priority, not a real threat assessment.
                        severity = "HIGH" if object_name == "person" else "MEDIUM"

                        print(
                            f"ALERT! {object_name} entered restricted zone. "
                            f"Tracking ID: {track_id}"
                        )

                        cursor.execute("""
                            INSERT INTO alerts
                            (object_name, tracking_id, event, timestamp, severity)
                            VALUES (?, ?, ?, ?, ?)
                        """, (
                            object_name,
                            track_id,
                            "Restricted Zone Intrusion",
                            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            severity
                        ))
                        conn.commit()
                        print(f"Alert Saved! Review Priority: {severity}")

                        # Upload alert record to Supabase.
                        try:
                            supabase.table("alerts").insert({
                                "object_name": object_name,
                                "tracking_id": int(track_id),
                                "event": "Restricted Zone Intrusion",
                                "timestamp": datetime.now().astimezone().isoformat(),
                                "severity": severity
                            }).execute()

                            print("Alert successfully uploaded to Supabase!")

                        except Exception as e:
                            print("Supabase Upload Error:", e)

                        cv2.putText(
                            annotated_frame,
                            "INTRUSION ALERT!",
                            (30, 50),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            1,
                            (0, 0, 255),
                            3
                        )

                        # Identify source video for evidence filename.
                        if isinstance(video_path, int):
                            video_label = "webcam"
                        else:
                            video_label = Path(video_path).stem

                        filename = (
                            f"outputs/{video_label}_alert_"
                            f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_"
                            f"{track_id}.jpg"
                        )

                        cv2.imwrite(filename, annotated_frame)
                        print(f"Alert Screenshot Saved: {filename}")

                        # Upload screenshot to Supabase Storage.
                        try:
                            with open(filename, "rb") as image_file:
                                supabase.storage.from_("ibvap-screenshots").upload(
                                    path=os.path.basename(filename),
                                    file=image_file,
                                    file_options={
                                        "content-type": "image/jpeg",
                                        "upsert": "true"
                                    }
                                )

                            print("Screenshot uploaded to Supabase Storage!")

                        except Exception as e:
                            print("Screenshot Upload Error:", e)

            # Display every frame, even when no tracked object is detected.
            cv2.imshow("IBVAP - Live Monitoring", annotated_frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    finally:
        cap.release()
        cv2.destroyAllWindows()

    print(f"Video Completed: {video_path}")


update_status("STOPPED")
conn.close()

print("\nAll Videos Processed!")
print("IBVAP Monitoring Completed!")
