# Multi-Client Computer Vision Monitor & Telemetry Pipeline (Sol's RNG)

A high-frequency, non-blocking multi-client window monitoring tool designed for the Roblox environment, utilizing multi-scale OpenCV template matching, custom statistical calibration, and an asynchronous multi-threaded webhook telemetry pipeline.

## 🛰️ Architecture Overview & Game Logic

This system serves as an external, zero-privilege monitoring framework optimized for tracking server-side item spawns within the Roblox title **Sol's RNG**. 

Because high-value items in Sol's RNG—specifically **Darklight Shards, Darklight Orbs, and Darklight Cores**—are technically server-sided assets that can only be picked up by players once discovered, immediate notification velocity is critical. By scraping the operating system's window handle graphics buffers across multiple concurrent game clients, this script processes real-time frame matrices through a scale-invariant computer vision loop. It dispatches instant notifications to downstream players before the server despawns or others claim the asset, completely bypassing any blockages on the primary execution thread.

### System Workflow

1. **Window Handle Acquisition:** Spreads thread workers across active OS process handles filtering for exact graphical window properties via `win32gui` (targeting multiple Roblox instances).
2. **High-Speed Frame Ingestion:** Captures raw display buffers directly via memory-mapped screen streaming arrays (`mss`).
3. **Multi-Scale Vector Matching:** Feeds frame matrices through an array of bi-linear resizing filters to ensure pattern recognition is robust against dynamic game window resizing.
4. **State Mapping & Single-Detection Throttle:** Normalizes target visual states (Shard, Orb, Core matches) and applies strict individual event debouncing to guarantee an item is only flagged on its initial frame detection.
5. **Asynchronous Telemetry Dispatch:** Uncouples network I/O from the processing loop by spinning up automated worker threads to fire off transactional JSON payloads to active Discord monitoring endpoints.

---

## 🛠️ Key Technical Features

* **Real-Time Server-Sided Asset Tracking:** Engineered specifically to solve the synchronization problem of physical server-sided asset spawns, giving users automated visual tracking advantages without manipulating internal game memory or violating client boundaries.
* **Asynchronous Multi-Threaded Architecture:** Network telemetry operations are completely decoupled into parallel daemon worker threads, keeping the core screen processing engine consistently operating under a strict `< 50ms` scan interval constraint.
* **Scale-Invariant Template Matching:** Implements an optimization array (`[0.95, 0.98, 1.0, 1.02, 1.05]`) that resizes raw template asset matrices dynamically. This ensures highly resilient matching thresholds even when clients are scaled to varying physical desktop coordinates.
* **Mathematical Calibration & Debouncing Matrix:** Normalizes highly volatile OpenCV cross-correlation matching values into a definitive `0.0 to 1.0` calibrated scale index. Integrates an explicit state cooldown mapping dictionary to eliminate telemetry floods.
* **Modern AI-Augmented Prototyping:** Engineered utilizing an AI-assisted rapid development loop—allocating resource consumption toward high-level systems design, data pipeline optimization, and concurrency debugging while accelerating syntax scaffolding.

---

## 💻 Tech Stack

* **Core Language:** Python 3.11+
* **Computer Vision & Graphics:** OpenCV (`cv2`), NumPy, `mss` (Multiple Screen Shots API)
* **OS Automation:** `pygetwindow`, `pywin32` (Windows Win32 API bindings)
* **Networking:** `requests` (Asynchronous worker threads execution)

---

## 🚀 Deployment & Local Setup

### 1. Prerequisites
Ensure you have Python installed along with your required windowing libraries:
```bash
pip install opencv-python numpy mss pygetwindow pywin32 requests
