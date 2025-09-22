# ui.py - FIXED VERSION with Unicode support and continuous recording
import asyncio
import json
import logging
import os
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional, Dict, Any
import subprocess
from pathlib import Path
import socket

# ---------- Config helpers ----------
def get_app_dir() -> Path:
    """Return directory for config when running source or frozen exe."""
    if getattr(sys, 'frozen', False):
        # PyInstaller onefile/onedir exe
        return Path(sys.executable).parent
    return Path(__file__).parent

def load_config() -> Dict[str, Any]:
    """Load config.json from application directory (no logging to avoid early logger ref)."""
    cfg = {}
    try:
        cfg_path = get_app_dir() / "config.json"
        if cfg_path.exists():
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        else:
            # Dev fallback: look alongside source
            dev_path = Path(__file__).parent / "config.json"
            if dev_path.exists():
                with open(dev_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
    except Exception:
        pass
    return cfg

# Install dependencies:
# pip install pystray pillow keyboard websocket-client python-dotenv pyperclip pynput

try:
    import pystray
    from PIL import Image, ImageDraw
    import keyboard
    import websocket
    from pystray import MenuItem as item
    from dotenv import load_dotenv
    import pyperclip
    from pynput.keyboard import Controller, Key
except ImportError:
    print("Installing required packages...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", 
                          "pystray", "pillow", "keyboard",  "pywin32"
                          "websocket-client", "python-dotenv", "pyperclip", "pynput"])
    import pystray
    from PIL import Image, ImageDraw
    import keyboard
    import websocket
    from pystray import MenuItem as item
    from dotenv import load_dotenv
    import pyperclip
    from pynput.keyboard import Controller, Key

# Initialize keyboard controller for Unicode support
keyboard_controller = Controller()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('ui_debug.log', mode='w', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

# Force UTF-8 encoding for console output
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except:
        pass

class DictationApp:
    def __init__(self):
        self.ws: Optional[websocket.WebSocketApp] = None
        self.ws_thread: Optional[threading.Thread] = None
        self.backend_process: Optional[subprocess.Popen] = None
        self.is_recording = False
        self.icon: Optional[pystray.Icon] = None
        self.ws_url = "ws://127.0.0.1:8753"
        self.hotkey = "ctrl+q"
        self.backend_script = Path(__file__).parent / "backend.py"
        self.backend_ready = False
        self.last_activity_time = time.time()
        self.activity_monitor_thread = None
        self.monitoring = False
        self.is_starting = False
        # Serialize clipboard usage to avoid interleaved save/restore races
        self.clipboard_lock = threading.Lock()

        # Load .env only in development (not when running packaged/frozen)
        if not getattr(sys, 'frozen', False):
            env_path = Path(__file__).parent / ".env"
            if env_path.exists():
                load_dotenv(env_path)
                logger.info(f"Loaded .env from {env_path}")
            else:
                logger.info(f"No .env file found at {env_path}")

        # Load config.json (used for hotkey always; API key only when packaged)
        cfg = load_config()
        if isinstance(cfg, dict) and cfg:
            # Apply hotkey override (both dev and packaged)
            hotkey_val = cfg.get("hotkey")
            if isinstance(hotkey_val, str) and hotkey_val.strip():
                self.hotkey = hotkey_val.strip()
                logger.info(f"Hotkey set from config.json: {self.hotkey}")

            # Apply API key only for packaged (frozen) runs
            if getattr(sys, 'frozen', False):
                api_key = cfg.get("api_key")
                if isinstance(api_key, str) and api_key.strip():
                    os.environ["SPEECHMATICS_API_KEY"] = api_key.strip()
                    os.environ["SPEECHDICTATION_FROM_CONFIG"] = "1"
                    logger.info("SPEECHMATICS_API_KEY loaded from config.json for packaged run")

        
    def create_icon_image(self, recording=False, starting=False):
        """Create system tray icon (red when recording, orange when starting, gray when idle)"""
        size = 64
        if recording:
            color = (255, 0, 0, 255)
        elif starting:
            color = (255, 165, 0, 255)
        else:
            color = (128, 128, 128, 255)
        
        image = Image.new('RGBA', (size, size), (255, 255, 255, 0))
        draw = ImageDraw.Draw(image)
        
        # Draw a microphone icon
        draw.rounded_rectangle(
            [size//3, size//5, 2*size//3, 3*size//5],
            radius=5,
            fill=color
        )
        draw.rectangle(
            [size//2-2, 3*size//5, size//2+2, 4*size//5],
            fill=color
        )
        draw.rectangle(
            [size//3, 4*size//5-2, 2*size//3, 4*size//5+2],
            fill=color
        )
        
        if recording:
            draw.ellipse(
                [3*size//4-4, size//4-4, 3*size//4+4, size//4+4],
                fill=(255, 255, 255, 255)
            )
        
        return image
    
    def is_port_open(self, port=8753, host='127.0.0.1'):
        """Check if backend port is open"""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1)
        result = sock.connect_ex((host, port))
        sock.close()
        return result == 0
    
    def start_backend(self):
        """Start the backend process if not running"""
        if self.is_port_open():
            logger.info("Backend already running on port 8753")
            self.backend_ready = True
            return True

        if not self.backend_script.exists():
            logger.error(f"Backend script not found at {self.backend_script}")
            self.show_notification("Error", "Backend script not found!")
            return False

        # For packaged exe, require API key (from config.json set earlier); for dev, backend reads .env itself
        is_packaged = getattr(sys, 'frozen', False)
        if is_packaged and not os.environ.get("SPEECHMATICS_API_KEY"):
            logger.error("Packaged run: SPEECHMATICS_API_KEY not set (expected via config.json)")
            self.show_notification("Error", "API key not found! Place config.json beside the application.")
            return False

        logger.info("Starting backend process...")
        try:
            # Start backend with proper environment
            env = os.environ.copy()

            # Only mark as packaged if actually running as frozen exe
            if is_packaged:
                env["SPEECHDICTATION_PACKAGED"] = "1"
                # Ensure the origin flag is set only if we loaded from config
                env["SPEECHDICTATION_FROM_CONFIG"] = os.environ.get("SPEECHDICTATION_FROM_CONFIG", "0")
            else:
                # In dev, explicitly clear the packaged flags to let backend load .env
                env.pop("SPEECHDICTATION_PACKAGED", None)
                env.pop("SPEECHDICTATION_FROM_CONFIG", None)

            if sys.platform == "win32":
                # Windows: use pythonw to avoid console window when available
                python_exe = sys.executable.replace('python.exe', 'pythonw.exe')
                if not Path(python_exe).exists():
                    python_exe = sys.executable

                self.backend_process = subprocess.Popen(
                    [python_exe, str(self.backend_script)],
                    env=env,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=str(self.backend_script.parent)
                )
            else:
                self.backend_process = subprocess.Popen(
                    [sys.executable, str(self.backend_script)],
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=str(self.backend_script.parent)
                )

            # Wait for backend to be ready
            max_attempts = 30  # 15 seconds timeout
            for i in range(max_attempts):
                time.sleep(0.5)
                if self.is_port_open():
                    logger.info("Backend started successfully and listening on port 8753")
                    self.backend_ready = True
                    return True

                # Check if process died
                if self.backend_process.poll() is not None:
                    stdout, stderr = self.backend_process.communicate()
                    try:
                        s_out = stdout.decode(errors="ignore") if stdout else ""
                        s_err = stderr.decode(errors="ignore") if stderr else ""
                    except Exception:
                        s_out, s_err = "", ""
                    logger.error(f"Backend process died. stdout: {s_out}, stderr: {s_err}")
                    self.show_notification("Error", "Backend failed to start. Check logs.")
                    return False

            logger.error("Backend failed to start within timeout")
            self.show_notification("Error", "Backend timeout - check if port 8753 is in use")
            return False

        except Exception as e:
            logger.error(f"Failed to start backend: {e}")
            self.show_notification("Error", f"Failed to start backend: {e}")
            return False
    
    def stop_backend(self):
        """Stop the backend process"""
        if self.backend_process:
            logger.info("Stopping backend process...")
            self.backend_process.terminate()
            try:
                self.backend_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.backend_process.kill()
            self.backend_process = None
            self.backend_ready = False
    
    def monitor_activity(self):
        """Monitor for silence and restart recording if needed"""
        while self.monitoring:
            if self.is_recording:
                # Check if we haven't received text for a while
                if time.time() - self.last_activity_time > 10:  # 10 seconds of inactivity
                    logger.info("No activity detected, restarting recording...")
                    # Restart recording
                    try:
                        if self.ws and self.ws.sock and self.ws.sock.connected:
                            # Stop and restart
                            self.ws.send(json.dumps({"action": "stop"}))
                            time.sleep(0.5)
                            options = {
                                "Language": "fa",
                                "EnablePartials": False,
                                "MaxDelay": 3.0,  # Increased max delay
                                "DigitMode": "Persian"
                            }
                            self.ws.send(json.dumps({"action": "start", "options": options}))
                            self.last_activity_time = time.time()
                    except Exception as e:
                        logger.error(f"Failed to restart recording: {e}")
            time.sleep(2)
    
    def connect_websocket(self):
        """Connect to backend WebSocket with retry logic"""
        def on_message(ws, message):
            try:
                data = json.loads(message)
                self.handle_backend_message(data)
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON from backend: {message}")
        
        def on_error(ws, error):
            logger.error(f"WebSocket error: {error}")
            self.is_recording = False
            self.is_starting = False
            self.update_icon()
            
            # Retry connection after error
            if self.backend_ready:
                time.sleep(2)
                self.reconnect_websocket()
        
        def on_close(ws, close_status_code, close_msg):
            logger.info("WebSocket closed")
            self.is_recording = False
            self.is_starting = False
            self.update_icon()
        
        def on_open(ws):
            logger.info("WebSocket connected successfully")
            self.show_notification("Ready", "Speech dictation ready. Press {} to start".format(self.hotkey))
        
        self.ws = websocket.WebSocketApp(
            self.ws_url,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
            on_open=on_open
        )
        
        self.ws_thread = threading.Thread(target=self.ws.run_forever)
        self.ws_thread.daemon = True
        self.ws_thread.start()
        
        # Start activity monitor
        self.monitoring = True
        self.activity_monitor_thread = threading.Thread(target=self.monitor_activity)
        self.activity_monitor_thread.daemon = True
        self.activity_monitor_thread.start()
    
    def reconnect_websocket(self):
        """Reconnect to WebSocket"""
        logger.info("Attempting to reconnect WebSocket...")
        if self.ws:
            self.ws.close()
        time.sleep(1)
        self.connect_websocket()
    
    def handle_backend_message(self, data: Dict[str, Any]):
        """Handle messages from backend"""
        msg_type = data.get("type")
        
        if msg_type == "final":
            text = data.get("text", "")
            if text:
                self.last_activity_time = time.time()  # Update activity time
                self.type_text_unicode(text)
        
        elif msg_type == "state":
            status = data.get("status")
            if status == "starting":
                # Avoid flicker: if we've already transitioned to started (red),
                # ignore a late-arriving 'starting' event.
                if not self.is_recording:
                    self.is_starting = True
                    self.update_icon()
            elif status == "started":
                self.is_starting = False
                self.is_recording = True
                self.last_activity_time = time.time()
                self.update_icon()
            elif status == "stopped":
                self.is_starting = False
                self.is_recording = False
                self.update_icon()
        
        elif msg_type == "error":
            error_msg = data.get("message", "Unknown error")
            logger.error(f"Backend error: {error_msg}")
            # Only show critical errors
            if "API" in error_msg or "connection" in error_msg.lower():
                self.show_notification("Error", error_msg)
            self.is_recording = False
            self.update_icon()
    
    def type_text_unicode(self, text: str):
        """Type Unicode text (including Farsi) using clipboard method with robust synchronization."""
        try:
            clean_text = text.strip()
            if not clean_text:
                return

            # Add space before if needed (for continuous dictation)
            if clean_text and clean_text[0] not in '.,!?;:،؛؟':
                clean_text = ' ' + clean_text

            logger.info(f"Typing Farsi text: {clean_text}")

            # Serialize clipboard operations to avoid races across rapid calls
            with self.clipboard_lock:
                # Save current clipboard safely
                try:
                    old_clipboard = pyperclip.paste()
                except Exception:
                    old_clipboard = None

                # Put text on clipboard and verify it stuck
                success = False
                for _ in range(10):
                    try:
                        pyperclip.copy(clean_text)
                        time.sleep(0.05)
                        if pyperclip.paste() == clean_text:
                            success = True
                            break
                    except Exception:
                        time.sleep(0.05)

                if not success:
                    logger.warning("Clipboard verification failed; proceeding with paste anyway")

                # Paste using keyboard shortcut
                try:
                    keyboard_controller.press(Key.ctrl)
                    keyboard_controller.press('v')
                    keyboard_controller.release('v')
                    keyboard_controller.release(Key.ctrl)
                except Exception as e:
                    logger.error(f"Failed to issue paste keystroke: {e}")
                    # Fallback: try direct typing (may not work for all Unicode)
                    self.type_text_fallback(clean_text)
                    return

                # Allow the target app enough time to read the clipboard before restoring
                time.sleep(0.25 if success else 0.35)

                # Restore old clipboard (if we captured it)
                if old_clipboard is not None:
                    try:
                        pyperclip.copy(old_clipboard)
                    except Exception as e:
                        logger.debug(f"Failed to restore previous clipboard: {e}")

        except Exception as e:
            logger.error(f"Failed to type text: {e}")
    
    def type_text_fallback(self, text: str):
        """Fallback method for typing text"""
        try:
            for char in text:
                keyboard_controller.type(char)
                time.sleep(0.001)
        except Exception as e:
            logger.error(f"Fallback typing failed: {e}")
    
    def toggle_recording(self):
        """Toggle recording on/off"""
        if not self.backend_ready:
            self.show_notification("Error", "Backend not ready")
            return
            
        if not self.ws or self.ws.sock is None or not self.ws.sock.connected:
            self.show_notification("Error", "Not connected to backend")
            self.reconnect_websocket()
            return
        
        try:
            if self.is_recording:
                self.ws.send(json.dumps({"action": "stop"}))
                logger.info("Sent stop command")
            else:
                # Show starting state immediately; backend will send 'starting' then 'started'
                self.is_starting = True
                self.is_recording = False
                self.update_icon()
                options = {
                    "Language": "fa",
                    "EnablePartials": False,
                    "MaxDelay": 3.0,  # Increased for better continuous speech
                    "DigitMode": "Persian"
                }
                self.ws.send(json.dumps({"action": "start", "options": options}))
                logger.info("Sent start command")
                self.last_activity_time = time.time()
        except Exception as e:
            logger.error(f"Failed to toggle recording: {e}")
            self.show_notification("Error", f"Failed to toggle: {e}")
    
    def update_icon(self):
        """Update system tray icon based on recording/starting state"""
        if self.icon:
            self.icon.icon = self.create_icon_image(self.is_recording, self.is_starting)
    
    def show_notification(self, title: str, message: str):
        """Show Windows notification"""
        if self.icon:
            try:
                self.icon.notify(message, title)
            except:
                pass  # Ignore notification errors
    
    def setup_tray_icon(self):
        """Setup system tray icon and menu"""
        menu = pystray.Menu(
            item(
                lambda _: f"{'Stop' if self.is_recording else 'Start'} Recording ({self.hotkey})",
                self.toggle_recording,
                default=True
            ),
            item("Restart Backend", self.restart_backend),
            pystray.Menu.SEPARATOR,
            item("Exit", self.quit_app)
        )
        
        self.icon = pystray.Icon(
            "SpeechDictation",
            self.create_icon_image(False),
            "Speech Dictation - Press {} to toggle".format(self.hotkey),
            menu
        )
    
    def restart_backend(self):
        """Restart the backend service"""
        self.stop_backend()
        time.sleep(1)
        if self.start_backend():
            time.sleep(2)
            self.reconnect_websocket()
    
    def setup_hotkey(self):
        """Setup global hotkey for toggle"""
        try:
            keyboard.add_hotkey(self.hotkey, self.toggle_recording)
            logger.info(f"Hotkey {self.hotkey} registered")
        except Exception as e:
            logger.error(f"Failed to register hotkey: {e}")
    
    def quit_app(self):
        """Clean shutdown"""
        logger.info("Quitting application...")
        
        self.monitoring = False
        
        if self.is_recording and self.ws:
            try:
                self.ws.send(json.dumps({"action": "stop"}))
            except:
                pass
        
        if self.ws:
            self.ws.close()
        
        self.stop_backend()
        
        if self.icon:
            self.icon.stop()
    
    def run(self):
        """Main run loop"""
        try:
            # Start backend
            if not self.start_backend():
                logger.error("Failed to start backend, exiting")
                return
            
            # Wait a bit more for backend to stabilize
            time.sleep(2)
            
            # Connect to backend
            self.connect_websocket()
            
            # Setup hotkey
            self.setup_hotkey()
            
            # Setup and run tray icon
            self.setup_tray_icon()
            
            # Show initial notification
            self.show_notification("Ready", f"Press {self.hotkey} to start dictation")
            
            self.icon.run()
            
        except KeyboardInterrupt:
            logger.info("Interrupted by user")
        except Exception as e:
            logger.error(f"Fatal error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            self.quit_app()

def main():
    app = DictationApp()
    app.run()

if __name__ == "__main__":
    main()