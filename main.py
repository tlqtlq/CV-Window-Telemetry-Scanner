import os
import time
import cv2
import numpy as np
import pygetwindow as gw
import requests
import mss
import traceback
import threading
import win32gui
import win32con
from PIL import Image
import io
from collections import defaultdict
from datetime import datetime

# --- Dynamic Relative Paths ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEBUG_SAVE_PATH = os.path.join(BASE_DIR, "debug_screenshots")
ITEM_IMAGES_DIR = os.path.join(BASE_DIR, "assets", "telemetry")
ACCOUNT_IMAGES_DIR = os.path.join(BASE_DIR, "assets", "templates")

# --- Configuration ---
TARGET_WINDOW_TITLE = "Roblox"  
SCAN_INTERVAL = 0.05
MATCH_THRESHOLD = 0.99  
COOLDOWN_PERIOD = 10.0  # Cooldown per account per item type
DEBUG_SAVE_SCREENSHOTS = False  # Set to True to save screenshots for debugging

# --- Structured Item Groups ---
# NOTE: Set your webhooks as environment variables locally to prevent theft.
ITEM_GROUPS = {
    "Shards": {
        "webhook_url": os.getenv("SHARDS_WEBHOOK_URL", "YOUR_WEBHOOK_URL_HERE"),
        "role_id": os.getenv("SHARDS_ROLE_ID", "YOUR_ROLE_ID_HERE"),
        "embed_image": "https://files.catbox.moe/wg67br.jpg",
        "title": "Darklight Shard Detected!"
    },
    "Orbs": {
        "webhook_url": os.getenv("ORBS_WEBHOOK_URL", "YOUR_WEBHOOK_URL_HERE"),
        "role_id": os.getenv("ORBS_ROLE_ID", "YOUR_ROLE_ID_HERE"),
        "embed_image": "https://files.catbox.moe/tb8t11.jpg",
        "title": "Darklight Orb Detected!"
    },
    "Cores": {
        "webhook_url": os.getenv("CORES_WEBHOOK_URL", "YOUR_WEBHOOK_URL_HERE"),
        "role_id": os.getenv("CORES_ROLE_ID", "YOUR_ROLE_ID_HERE"),
        "embed_image": "https://files.catbox.moe/4eklzc.jpg",
        "title": "Darklight Core Detected!"
    }
}

# --- Precise Asset Mapping with Local File Names ---
ASSET_CONFIG = {
    "1_Darklight_Shard": {
        "group": "Shards", 
        "variant": 1, 
        "base": 0.5200, 
        "peak": 0.6700, 
        "filename": "_1Shard.PNG"
    },
    "2_Darklight_Shard": {
        "group": "Shards", 
        "variant": 2, 
        "base": 0.5000, 
        "peak": 0.6800, 
        "filename": "_2Shard.PNG"
    },
    "1_Darklight_Orb": {
        "group": "Orbs", 
        "variant": 1, 
        "base": 0.5200, 
        "peak": 0.6700, 
        "filename": "_1Orb.PNG"
    },
    "2_Darklight_Orb": {
        "group": "Orbs", 
        "variant": 2, 
        "base": 0.5000, 
        "peak": 0.6800, 
        "filename": "_2Orb.PNG"
    },
    "1_Darklight_Core": {
        "group": "Cores", 
        "variant": 1, 
        "base": 0.5200, 
        "peak": 0.6700, 
        "filename": "_1Core.PNG"
    },
    "2_Darklight_Core": {
        "group": "Cores", 
        "variant": 2, 
        "base": 0.5400, 
        "peak": 0.6800, 
        "filename": "_2Core.PNG"
    }
}

# --- Account Assets with Local File Names ---
ACCOUNT_ASSETS = {
    "baxnoshotLP": {
        "base": 0.5000, 
        "peak": 0.7000, 
        "filename": "baxnoshotLP.PNG",
        "join_link": "YOUR_PRIVATE_SERVER_LINK_HERE"
    },
    "tiq_h": {
        "base": 0.5000, 
        "peak": 0.7000, 
        "filename": "tiq_h.PNG",
        "join_link": "YOUR_PRIVATE_SERVER_LINK_HERE"
    },
    "Antislushmatic": {
        "base": 0.5000, 
        "peak": 0.7000, 
        "filename": "Antislushmatic.PNG",
        "join_link": "YOUR_PRIVATE_SERVER_LINK_HERE"
    },
    "tlq_h2": {
        "base": 0.5000, 
        "peak": 0.7000, 
        "filename": "tlq_h2.PNG",
        "join_link": "YOUR_PRIVATE_SERVER_LINK_HERE"
    }
}

item_templates = {}
account_templates = {}
template_dims = {}

# Store the BEST scores EVER seen (persistent across all scans)
persistent_best_raw = {acc: 0.0 for acc in ACCOUNT_ASSETS.keys()}
persistent_best_cal = {acc: 0.0 for acc in ACCOUNT_ASSETS.keys()}
persistent_best_dims = {acc: (0, 0) for acc in ACCOUNT_ASSETS.keys()}

debug_scores = {
    acc: {"raw": 0.0, "cal": 0.0, "scr_w": 0, "scr_h": 0, "tpl_w": 0, "tpl_h": 0} 
    for acc in ACCOUNT_ASSETS.keys()
}

account_cooldowns = {acc: {"Shards": 0.0, "Orbs": 0.0, "Cores": 0.0} for acc in ACCOUNT_ASSETS.keys()}
last_detection_time = 0
MIN_DETECTION_INTERVAL = 0.5

def debug_printer_loop():
    global debug_scores
    while True:
        time.sleep(2.0)
        print("\n" + "="*80)
        print(f" [ADVANCED DIAGNOSTICS LOG] - {time.strftime('%H:%M:%S')}")
        print("="*80)
        
        try:
            roblox_windows = gw.getWindowsWithTitle(TARGET_WINDOW_TITLE)
            roblox_windows = [w for w in roblox_windows if w.title == TARGET_WINDOW_TITLE]
            
            if roblox_windows:
                print(f"✅ Found {len(roblox_windows)} Roblox window(s) (exact match)")
                for idx, w in enumerate(roblox_windows):
                    if win32gui.IsWindowVisible(w._hWnd):
                        rect = win32gui.GetWindowRect(w._hWnd)
                        print(f"   Window {idx+1}: {rect[2]-rect[0]}x{rect[3]-rect[1]} px (Visible) - Title: '{w.title}'")
                    else:
                        print(f"   Window {idx+1}: Hidden")
            else:
                print("❌ No Roblox windows found! (exact match required)")
        except Exception as e:
            print(f"⚠️ Error checking windows: {e}")
        
        print("-"*80)
        
        for acc, data in debug_scores.items():
            raw = data["raw"]
            cal = data["cal"]
            sw, sh = data["scr_w"], data["scr_h"]
            tw, th = data["tpl_w"], data["tpl_h"]
            
            status = "🎯 DETECTED" if cal >= MATCH_THRESHOLD else "❌ NOT FOUND"
            
            cooldown_status = []
            for item_type in ["Shards", "Orbs", "Cores"]:
                time_since = time.time() - account_cooldowns[acc][item_type]
                if time_since < COOLDOWN_PERIOD:
                    cooldown_status.append(f"{item_type}: {COOLDOWN_PERIOD - time_since:.1f}s remaining")
            
            print(f"• {acc.ljust(16)} | Status: {status} | Calibrated: {cal:.4f} | Raw OpenCV: {raw:.4f}")
            print(f"   ┗━ Captured Window Area: {sw}x{sh} px  |  Template Size: {tw}x{th} px")
            if cooldown_status:
                print(f"   ┗━ ⏳ Cooldown: {', '.join(cooldown_status)}")
            
            if tw == 0 or th == 0:
                print(f"   ┗━ ⚠️ ERROR: Template image for {acc} is empty or failed to load.")
            elif sw == 0 or sh == 0:
                print(f"   ┗━ ⚠️ WARNING: Failed to capture window for {acc}.")
        print("="*80 + "\n")

def load_image_from_local(directory, filename):
    try:
        full_path = os.path.join(directory, filename)
        if os.path.exists(full_path):
            img = cv2.imread(full_path, cv2.IMREAD_COLOR)
            if img is not None and img.size > 0:
                print(f"✅ Loaded: {filename} ({img.shape[1]}x{img.shape[0]} px)")
                return img
            else:
                print(f"❌ Failed to load: {filename}")
                return None
        else:
            print(f"❌ File not found: {full_path}")
            return None
    except Exception as e:
        print(f"❌ Error loading {filename}: {e}")
        return None

def setup_local_assets():
    global item_templates, account_templates, template_dims
    
    print("="*60)
    print("LOADING ASSETS FROM LOCAL DIRECTORIES")
    print("="*60)
    print(f"Item images directory: {ITEM_IMAGES_DIR}")
    print(f"Account images directory: {ACCOUNT_IMAGES_DIR}\n")
    
    # Ensure asset directories exist
    os.makedirs(ITEM_IMAGES_DIR, exist_ok=True)
    os.makedirs(ACCOUNT_IMAGES_DIR, exist_ok=True)
    
    item_templates = {}
    print("[ITEM TEMPLATES]")
    for var_name, config in ASSET_CONFIG.items():
        img = load_image_from_local(ITEM_IMAGES_DIR, config["filename"])
        if img is not None:
            item_templates[var_name] = img
            print(f"✓ Loaded: {var_name} ({img.shape[1]}x{img.shape[0]} px)")
        else:
            print(f"✗ Failed to load: {var_name}")

    account_templates = {}
    template_dims = {}
    print("\n[ACCOUNT TEMPLATES]")
    for acc_name, config in ACCOUNT_ASSETS.items():
        img = load_image_from_local(ACCOUNT_IMAGES_DIR, config["filename"])
        if img is not None:
            template_dims[acc_name] = (img.shape[1], img.shape[0])
            account_templates[acc_name] = img
            print(f"✓ Loaded: {acc_name} ({img.shape[1]}x{img.shape[0]} px)")
        else:
            template_dims[acc_name] = (0, 0)
            print(f"✗ Failed to load: {acc_name}")

    print(f"\n✅ Loaded {len(item_templates)} item templates and {len(account_templates)} account templates")
    return item_templates, account_templates

def match_template_advanced(screen_img, template_img):
    try:
        if template_img is None or screen_img is None:
            return 0.0
            
        if template_img.shape[0] > screen_img.shape[0] or template_img.shape[1] > screen_img.shape[1]:
            return 0.0
        
        best_score = 0.0
        try:
            result = cv2.matchTemplate(screen_img, template_img, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, _ = cv2.minMaxLoc(result)
            best_score = max(best_score, max_val)
        except Exception as e:
            pass
        
        # Try different scales
        scales = [0.95, 0.98, 1.0, 1.02, 1.05]
        for scale in scales:
            if scale == 1.0:
                continue
            h, w = template_img.shape[:2]
            new_h = int(h * scale)
            new_w = int(w * scale)
            
            if new_h <= screen_img.shape[0] and new_w <= screen_img.shape[1] and new_h > 10 and new_w > 10:
                resized = cv2.resize(template_img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
                try:
                    result = cv2.matchTemplate(screen_img, resized, cv2.TM_CCOEFF_NORMED)
                    _, max_val, _, _ = cv2.minMaxLoc(result)
                    best_score = max(best_score, max_val)
                except:
                    continue
        
        return best_score
    except Exception as e:
        return 0.0

def scale_to_perfect_score(raw_score, base, peak):
    if raw_score <= base:
        return 0.0
    calibrated = (raw_score - base) / (peak - base)
    return min(round(calibrated, 4), 1.0000)

def capture_window_mss(hwnd):
    try:
        rect = win32gui.GetWindowRect(hwnd)
        left, top, right, bottom = rect
        width = right - left
        height = bottom - top
        
        if width <= 0 or height <= 0:
            return None
        
        with mss.mss() as sct:
            monitor = {
                "left": left,
                "top": top,
                "width": width,
                "height": height
            }
            screenshot = sct.grab(monitor)
            
            img = np.array(screenshot)
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
            
            return img
    except Exception as e:
        return None

def get_roblox_windows():
    roblox_windows = []
    try:
        all_windows = gw.getAllWindows()
        for w in all_windows:
            if w.title == TARGET_WINDOW_TITLE:
                if win32gui.IsWindowVisible(w._hWnd):
                    rect = win32gui.GetWindowRect(w._hWnd)
                    width = rect[2] - rect[0]
                    height = rect[3] - rect[1]
                    if width > 100 and height > 100:
                        roblox_windows.append(w)
        return roblox_windows
    except Exception as e:
        print(f"⚠️ Error finding windows: {e}")
        return []

def send_webhook_async(group_name, account_owner=None):
    try:
        group_cfg = ITEM_GROUPS[group_name]
        
        # If the webhook URL is a placeholder, do not attempt to send
        if group_cfg["webhook_url"] == "YOUR_WEBHOOK_URL_HERE":
            print(f"⚠️ Webhook not configured for {group_name}. Skipping dispatch.")
            return

        description_lines = []
        current_epoch_time = int(time.time())
        
        display_account = account_owner if account_owner else "Unknown Account"
        join_link = ACCOUNT_ASSETS[account_owner]['join_link'] if account_owner in ACCOUNT_ASSETS else "Not Available"

        description_lines.append(f"**Account:** `{display_account}`")
        description_lines.append("")
        description_lines.append(f"**Join link:** [Click to join]({join_link})")
        description_lines.append("")
        description_lines.append(f"**Posted:** <t:{current_epoch_time}:R>")

        role_mention = f"<@&{group_cfg['role_id']}>" if group_cfg['role_id'] != "YOUR_ROLE_ID_HERE" else ""

        payload = {
            "content": role_mention,
            "embeds": [
                {
                    "title": group_cfg["title"],
                    "description": "\n".join(description_lines),
                    "color": 0x000000,
                    "image": {"url": group_cfg["embed_image"]},
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                }
            ]
        }
        requests.post(group_cfg["webhook_url"], json=payload, timeout=2)
        print(f"📤 Webhook sent for {account_owner} - {group_name}")
    except Exception as e:
        print(f"❌ Failed to send webhook: {e}")

def send_embedded_discord_notification(group_name, account_owner=None):
    thread = threading.Thread(target=send_webhook_async, args=(group_name, account_owner))
    thread.daemon = True
    thread.start()

def main():
    global item_templates, account_templates, debug_scores, template_dims
    global account_cooldowns, last_detection_time
    global persistent_best_raw, persistent_best_cal, persistent_best_dims
    
    print("=" * 60)
    print("DARKLIGHT ASSET SCANNER - NO ADMIN REQUIRED")
    print("=" * 60)
    print(f"Targeting EXACT window title: '{TARGET_WINDOW_TITLE}'\n")
    
    item_templates, account_templates = setup_local_assets()
    
    if not account_templates:
        print("\n❌ ERROR: No account templates loaded! Please place your image assets in the generated 'assets/' directories.")
        return
    
    debug_thread = threading.Thread(target=debug_printer_loop, daemon=True)
    debug_thread.start()

    print("\n🔍 Starting scan loop... Press Ctrl+C to stop.\n")
    
    window_found_printed = False
    scan_counter = 0
    
    while True:
        try:
            loop_start = time.time()
            current_time = time.time()
            scan_counter += 1
            
            roblox_windows = get_roblox_windows()

            if not roblox_windows:
                if not window_found_printed:
                    print(f"⏳ Waiting for window with exact title '{TARGET_WINDOW_TITLE}'...")
                    window_found_printed = False
                time.sleep(SCAN_INTERVAL)
                continue
            else:
                if not window_found_printed:
                    print(f"✅ Found {len(roblox_windows)} window(s) with exact title '{TARGET_WINDOW_TITLE}'")
                    window_found_printed = True

            # Track best scores for THIS scan cycle
            scan_best_raw = {acc: 0.0 for acc in ACCOUNT_ASSETS.keys()}
            scan_best_cal = {acc: 0.0 for acc in ACCOUNT_ASSETS.keys()}
            scan_best_dims = {acc: (0, 0) for acc in ACCOUNT_ASSETS.keys()}

            for window in roblox_windows:
                target_hwnd = window._hWnd
                
                rect = win32gui.GetWindowRect(target_hwnd)
                w_width = rect[2] - rect[0]
                w_height = rect[3] - rect[1]

                screen_img = capture_window_mss(target_hwnd)
                if screen_img is None:
                    continue

                # Update dimensions
                for acc in ACCOUNT_ASSETS.keys():
                    if w_width > scan_best_dims[acc][0]:
                        scan_best_dims[acc] = (w_width, w_height)

                # Check each account
                for acc_name, acc_img in account_templates.items():
                    try:
                        if acc_img is not None and acc_img.size > 0:
                            if acc_img.shape[0] <= w_height and acc_img.shape[1] <= w_width:
                                raw_match_score = match_template_advanced(screen_img, acc_img)
                                acc_cfg = ACCOUNT_ASSETS[acc_name]
                                calibrated_acc_score = scale_to_perfect_score(raw_match_score, acc_cfg["base"], acc_cfg["peak"])
                                
                                # Print high scores
                                if raw_match_score > 0.3:
                                    print(f"🔍 {acc_name} - Raw: {raw_match_score:.4f}, Calibrated: {calibrated_acc_score:.4f}")
                                
                                # Update scan best scores
                                if calibrated_acc_score > scan_best_cal[acc_name]:
                                    scan_best_raw[acc_name] = raw_match_score
                                    scan_best_cal[acc_name] = calibrated_acc_score
                                
                                # Update PERSISTENT best scores (never decrease)
                                if calibrated_acc_score > persistent_best_cal[acc_name]:
                                    persistent_best_raw[acc_name] = raw_match_score
                                    persistent_best_cal[acc_name] = calibrated_acc_score
                                    persistent_best_dims[acc_name] = (w_width, w_height)
                                
                                # Check for detection
                                if calibrated_acc_score >= MATCH_THRESHOLD:
                                    # Check items
                                    for var_name, template_img in item_templates.items():
                                        try:
                                            if template_img is not None and template_img.size > 0:
                                                if template_img.shape[0] <= w_height and template_img.shape[1] <= w_width:
                                                    item_raw = match_template_advanced(screen_img, template_img)
                                                    cfg = ASSET_CONFIG[var_name]
                                                    item_cal = scale_to_perfect_score(item_raw, cfg["base"], cfg["peak"])
                                                    
                                                    if item_cal >= MATCH_THRESHOLD:
                                                        winner_group = cfg["group"]
                                                        winner_variant = cfg["variant"]
                                                        
                                                        time_since_last = current_time - account_cooldowns[acc_name][winner_group]
                                                        time_since_any = current_time - last_detection_time
                                                        
                                                        if time_since_last >= COOLDOWN_PERIOD and time_since_any >= MIN_DETECTION_INTERVAL:
                                                            print(f"\n🎯 DETECTED [{acc_name}]: {winner_group} - Variant {winner_variant}")
                                                            print(f"   Raw: {item_raw:.4f}, Calibrated: {item_cal:.4f}")
                                                            
                                                            send_embedded_discord_notification(winner_group, acc_name)
                                                            
                                                            account_cooldowns[acc_name][winner_group] = current_time
                                                            last_detection_time = current_time
                                                        else:
                                                            if time_since_last < COOLDOWN_PERIOD:
                                                                print(f"⏳ [{acc_name}] {winner_group} on cooldown ({COOLDOWN_PERIOD - time_since_last:.1f}s remaining)")
                                        except Exception:
                                            continue
                    except Exception as e:
                        continue

            # Update debug scores with PERSISTENT best values (never reset to 0)
            for acc in ACCOUNT_ASSETS.keys():
                tw, th = template_dims.get(acc, (0, 0))
                sw, sh = persistent_best_dims[acc]
                
                # Use persistent best values - they never go down!
                debug_scores[acc] = {
                    "raw": persistent_best_raw[acc],
                    "cal": persistent_best_cal[acc],
                    "scr_w": sw if sw > 0 else 1936,
                    "scr_h": sh if sh > 0 else 1048,
                    "tpl_w": tw,
                    "tpl_h": th
                }

        except KeyboardInterrupt:
            print("\n\n🛑 Stopped by user.")
            break
        except Exception as e:
            print(f"\n[Error] {e}")
            traceback.print_exc()
        
        sleep_time = SCAN_INTERVAL - (time.time() - loop_start)
        if sleep_time > 0:
            time.sleep(sleep_time)

if __name__ == "__main__":
    main()
