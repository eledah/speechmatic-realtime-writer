import asyncio
import json
import logging
import os
import signal
import sys
from dataclasses import dataclass
from typing import Any, Dict, Optional, Callable

# Third-party deps:
#   pip install speechmatics-rt pyaudio websockets python-dotenv
try:
    from dotenv import load_dotenv
    import websockets
    from websockets.legacy.server import WebSocketServerProtocol
    from websockets.exceptions import ConnectionClosed, ConnectionClosedOK
    from speechmatics.rt import (
        AsyncClient,
        AudioEncoding,
        AudioFormat,
        Microphone,
        OperatingPoint,
        ServerMessageType,
        TranscriptResult,
        TranscriptionConfig,
    )
except Exception as e:
    print(
        "Error importing dependencies. Install with: pip install speechmatics-rt pyaudio websockets python-dotenv",
        file=sys.stderr,
    )
    raise

# ----------------------------
# Logging
# ----------------------------
# Force UTF-8 on Windows consoles to avoid UnicodeEncodeError when printing Persian text
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    # Fallback silently if reconfigure isn't available (older Python or redirected streams)
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("backend_debug.log", mode="w", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

# ----------------------------
# Configuration
# ----------------------------

DEFAULT_BIND_HOST = "127.0.0.1"
DEFAULT_BIND_PORT = 8753
DEFAULT_CONNECTION_URL = "wss://eu2.rt.speechmatics.com/v2"
DEFAULT_LANGUAGE = "fa"
DEFAULT_ENABLE_PARTIALS = False
DEFAULT_MAX_DELAY = 1.5
DEFAULT_EOU_SILENCE = 0.8  # seconds (approximate behavior implemented)

# Microphone/audio defaults for speechmatics-rt SDK
SAMPLE_RATE = 16000
CHUNK_SIZE = 4096
AUDIO_ENCODING = AudioEncoding.PCM_S16LE  # widely supported

# ----------------------------
# Data Models
# ----------------------------

@dataclass
class StartOptions:
    language: str = DEFAULT_LANGUAGE
    enable_partials: bool = DEFAULT_ENABLE_PARTIALS
    max_delay: float = DEFAULT_MAX_DELAY
    digit_mode: str = "Persian"  # "Latin" or "Persian"

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "StartOptions":
        return StartOptions(
            language=d.get("Language", DEFAULT_LANGUAGE),
            enable_partials=bool(d.get("EnablePartials", DEFAULT_ENABLE_PARTIALS)),
            max_delay=float(d.get("MaxDelay", DEFAULT_MAX_DELAY)),
            digit_mode=str(d.get("DigitMode", "Persian")),
        )

# ----------------------------
# Speechmatics Real-time Session (speechmatics-rt)
# ----------------------------

class RealtimeTranscriber:
    """
    Transcriber based on the new speechmatics-rt SDK.

    Lifecycle:
      - start(opts): starts microphone, opens RT session, streams audio in a background task
      - stop(): stops microphone, ends session, awaits background task
      - events are forwarded to event_sink as UI-friendly messages
    """

    def __init__(
        self,
        api_key: str,
        connection_url: str,
        event_sink: Callable[[Dict[str, Any]], None],
    ):
        self.api_key = api_key
        self.connection_url = connection_url
        self.event_sink = event_sink

        self._mic: Optional[Microphone] = None
        self._runner_task: Optional[asyncio.Task] = None
        self._stop_event: Optional[asyncio.Event] = None
        self._running: bool = False

    def _emit(self, msg: Dict[str, Any]) -> None:
        try:
            self.event_sink(msg)
        except Exception as e:
            logger.error(f"Error emitting event: {e}")

    async def _runner(self, opts: StartOptions) -> None:
        """
        Background coroutine that owns the AsyncClient context and streams audio frames.
        """
        # Ensure SDK picks up credentials/URL from environment (preferred way per sdk samples)
        os.environ["SPEECHMATICS_API_KEY"] = self.api_key
        # Some environments use SPEECHMATICS_URL; keep backwards variable SPEECHMATICS_RT_URL for compatibility
        if self.connection_url:
            os.environ["SPEECHMATICS_URL"] = self.connection_url
            os.environ["SPEECHMATICS_RT_URL"] = self.connection_url

        # Configure audio format and transcription
        audio_format = AudioFormat(
            encoding=AUDIO_ENCODING,
            chunk_size=CHUNK_SIZE,
            sample_rate=SAMPLE_RATE,
        )
        transcription_config = TranscriptionConfig(
            language=opts.language,
            enable_partials=False,  # force backend to suppress partials
            max_delay=opts.max_delay,
            operating_point=OperatingPoint.ENHANCED,
        )

        # Create microphone
        self._mic = Microphone(
            sample_rate=audio_format.sample_rate,
            chunk_size=audio_format.chunk_size,
            device_index=None,  # default device; UI can be extended to select
        )

        if not self._mic.start():
            err = "PyAudio not installed or microphone not available. Install with: pip install pyaudio"
            logger.error(err)
            self._emit({"type": "error", "message": err})
            self._emit({"type": "state", "status": "stopped"})
            return

        # Run client and stream audio
        try:
            self._emit({"type": "state", "status": "starting"})
            logger.info("Starting asynchronous transcription session...")

            async with AsyncClient() as client:
                # Register transcript event handlers
                @client.on(ServerMessageType.ADD_TRANSCRIPT)
                def _handle_final(message):
                    try:
                        result = TranscriptResult.from_message(message)
                        transcript = result.metadata.transcript
                        if transcript:
                            logger.info(f"Final (chunk) transcript: '{transcript}'")
                            # Emit each final chunk immediately for word-by-word typing
                            self._emit({"type": "final", "text": transcript})
                    except Exception as e:
                        logger.error(f"Error processing final transcript: {e}")

                @client.on(ServerMessageType.ADD_PARTIAL_TRANSCRIPT)
                def _handle_partial(message):
                    try:
                        result = TranscriptResult.from_message(message)
                        transcript = result.metadata.transcript
                        if transcript:
                            # Suppress partials to UI: log only
                            logger.debug(f"Partial transcript (suppressed): '{transcript}'")
                            # Do not emit partials
                    except Exception as e:
                        logger.error(f"Error processing partial transcript: {e}")

                # Optional: End-of-utterance if provided by SDK enum
                EOU = getattr(ServerMessageType, "END_OF_UTTERANCE", None)
                if EOU is not None:
                    @client.on(EOU)  # type: ignore[misc]
                    def _handle_eou(_message):
                        try:
                            logger.info("End of utterance detected")
                            self._emit({"type": "eou"})
                        except Exception as e:
                            logger.error(f"Error processing EOU: {e}")

                # Start session (SDK reads API key and URL from environment)
                await client.start_session(
                    transcription_config=transcription_config,
                    audio_format=audio_format,
                )

                logger.info("Microphone started - streaming audio")
                self._emit({"type": "state", "status": "started"})

                # Stream loop
                assert self._stop_event is not None
                while not self._stop_event.is_set():
                    frame = await self._mic.read(audio_format.chunk_size)
                    if not frame:
                        await asyncio.sleep(0)  # yield
                        continue
                    await client.send_audio(frame)

                # Graceful stop: stop session before leaving context
                try:
                    # Not all SDK versions expose an explicit stop; context exit is usually enough
                    if hasattr(client, "stop_session"):
                        await client.stop_session()  # type: ignore[attr-defined]
                except Exception as e:
                    logger.warning(f"Non-fatal error during stop_session: {e}")

        except asyncio.CancelledError:
            logger.info("Transcription session cancelled")
        except Exception as e:
            logger.error(f"Transcriber error: {e}")
            self._emit({"type": "error", "message": f"Transcriber error: {e}"})
        finally:
            # Ensure mic is closed
            try:
                if self._mic is not None:
                    self._mic.stop()
            except Exception as e:
                logger.error(f"Error stopping microphone: {e}")
            self._mic = None
            self._emit({"type": "state", "status": "stopped"})

    def start(self, opts: StartOptions) -> None:
        if self._running:
            logger.warning("Transcriber already running")
            return
        logger.info("Starting transcriber...")
        self._running = True
        self._stop_event = asyncio.Event()
        # Spawn runner task
        loop = asyncio.get_running_loop()
        self._runner_task = loop.create_task(self._runner(opts))

    async def stop(self) -> None:
        if not self._running:
            logger.debug("Stop called but transcriber not running")
            return
        logger.info("Stopping transcriber...")
        self._running = False
        try:
            if self._stop_event is not None:
                self._stop_event.set()
        except Exception as e:
            logger.error(f"Error signaling stop: {e}")

        # Wait for background runner to finish
        if self._runner_task:
            try:
                await asyncio.wait_for(self._runner_task, timeout=10.0)
                logger.info("Transcriber stopped successfully")
            except Exception as e:
                logger.error(f"Error waiting for runner task: {e}")
        self._runner_task = None
        self._stop_event = None

# ----------------------------
# WebSocket IPC Server
# ----------------------------

class IPCServer:
    """
    A simple WS server:
      - UI connects to ws://127.0.0.1:8753
      - UI sends: {"action": "start", "options": {...}} to start
                  {"action": "stop"} to stop
      - Server sends events:
           {"type":"partial","text": "..."}
           {"type":"final","text": "..."}
           {"type":"eou"}
           {"type":"state","status":"starting|started|stopped"}
           {"type":"error","message":"..."}
    """

    def __init__(self, host: str, port: int, api_key: str, connection_url: str):
        self.host = host
        self.port = port
        self.api_key = api_key
        self.connection_url = connection_url
        self._transcriber: Optional[RealtimeTranscriber] = None
        self._client_websocket: Optional[websockets.WebSocketServerProtocol] = None
        self._send_lock = asyncio.Lock()
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    async def _send(self, msg: Dict[str, Any]):
        if self._client_websocket is None:
            logger.debug("No client connected, skipping send")
            return
        try:
            data = json.dumps(msg, ensure_ascii=False)
            logger.debug(f"Sending to UI: {data}")
            async with self._send_lock:
                await self._client_websocket.send(data)
        except (ConnectionClosed, ConnectionClosedOK) as e:
            # Benign: UI has already closed the socket
            logger.debug(f"UI connection closed while sending: {e}")
        except Exception as e:
            # Downgrade common close-frame race to debug
            if "no close frame received or sent" in str(e):
                logger.debug(f"UI connection closed (no close frame): {e}")
            else:
                logger.error(f"Failed to send message to UI: {e}")

    def _event_sink(self, msg: Dict[str, Any]):
        # Called from transcriber callbacks (same event loop)
        logger.debug(f"Event from transcriber: {msg}")
        if self.loop is None or self.loop.is_closed():
            return
        self.loop.call_soon_threadsafe(asyncio.create_task, self._send(msg))

    async def _handle_message(self, message: str):
        try:
            data = json.loads(message)
        except Exception:
            logger.error(f"Failed to parse JSON message: {message}")
            await self._send({"type": "error", "message": "Invalid JSON"})
            return

        action = data.get("action")
        logger.info(f"Handling action: {action}")

        if action == "start":
            if self._transcriber is not None:
                logger.warning("Start requested but transcriber already running")
                await self._send({"type": "error", "message": "Already running"})
                return
            opts = StartOptions.from_dict(data.get("options", {}))
            logger.info(
                f"Starting transcriber with options: language={opts.language}, partials={opts.enable_partials}, max_delay={opts.max_delay}"
            )
            self._transcriber = RealtimeTranscriber(
                api_key=self.api_key,
                connection_url=self.connection_url,
                event_sink=self._event_sink,
            )
            try:
                self._transcriber.start(opts)
                # Immediate feedback that start was requested; detailed states come from transcriber
                await self._send({"type": "state", "status": "started"})
            except Exception as e:
                logger.error(f"Failed to start transcriber: {e}")
                self._transcriber = None
                await self._send({"type": "error", "message": f"Failed to start: {e}"})
        elif action == "stop":
            logger.info("Stopping transcriber")
            await self._stop_transcriber()
        else:
            logger.warning(f"Unknown action: {action}")
            await self._send({"type": "error", "message": f"Unknown action: {action}"})

    async def _stop_transcriber(self):
        if self._transcriber is None:
            logger.debug("No transcriber to stop")
            await self._send({"type": "state", "status": "stopped"})
            return
        logger.info("Stopping transcriber via IPC")
        try:
            await self._transcriber.stop()
        except Exception as e:
            logger.error(f"Error stopping transcriber: {e}")
        self._transcriber = None
        await self._send({"type": "state", "status": "stopped"})

    async def handler(self, websocket: WebSocketServerProtocol):
        logger.info("UI client connected to WebSocket")
        # Only one client supported for simplicity
        if self._client_websocket is not None:
            logger.warning("Another client tried to connect, rejecting")
            await websocket.close(code=1013, reason="Another client is connected")
            return

        self._client_websocket = websocket
        try:
            async for message in websocket:
                logger.debug(f"Received message from UI: {message}")
                await self._handle_message(message)
        except websockets.ConnectionClosed:
            logger.info("UI client disconnected")
        finally:
            await self._stop_transcriber()
            self._client_websocket = None

    async def run(self):
        logger.info(f"Starting backend IPC server at ws://{self.host}:{self.port}")
        async with websockets.serve(self.handler, self.host, self.port, ping_interval=20, ping_timeout=20):
            await asyncio.Future()  # run forever

# ----------------------------
# Entrypoint
# ----------------------------

def load_api_key() -> str:
    # In packaged mode, enforce that API key originates from config.json
    if os.environ.get("SPEECHDICTATION_PACKAGED") == "1":
        if os.environ.get("SPEECHDICTATION_FROM_CONFIG") != "1":
            logger.error("Packaged mode: API key must be provided via config.json. Aborting.")
            sys.exit(1)
    key = os.environ.get("SPEECHMATICS_API_KEY")
    if not key:
        logger.error("SPEECHMATICS_API_KEY environment variable is not set.")
        sys.exit(1)
    logger.info("API key loaded successfully")
    return key

async def main():
    logger.info("Starting backend service...")
    # Only load .env in development; packaged exe must NOT read from .env.
    if os.environ.get("SPEECHDICTATION_PACKAGED") != "1":
        load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))
    api_key = load_api_key()
    bind_host = os.environ.get("BACKEND_BIND_HOST", DEFAULT_BIND_HOST)
    bind_port = int(os.environ.get("BACKEND_BIND_PORT", str(DEFAULT_BIND_PORT)))
    connection_url = os.environ.get("SPEECHMATICS_RT_URL", DEFAULT_CONNECTION_URL)

    # Surface URL to SDK via environment for consistency
    os.environ["SPEECHMATICS_URL"] = connection_url
    os.environ["SPEECHMATICS_RT_URL"] = connection_url

    logger.info(f"Configuration: host={bind_host}, port={bind_port}, sm_url={connection_url}")
    server = IPCServer(bind_host, bind_port, api_key, connection_url)
    server.loop = asyncio.get_running_loop()

    # Graceful shutdown
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _signal_handler():
        stop_event.set()

    for sig in (getattr(signal, "SIGINT", None), getattr(signal, "SIGTERM", None)):
        if sig is None:
            continue
        try:
            loop.add_signal_handler(sig, _signal_handler)
        except NotImplementedError:
            # Windows may not support all signal handlers in asyncio
            pass

    server_task = asyncio.create_task(server.run())
    await stop_event.wait()
    server_task.cancel()
    try:
        await server_task
    except Exception:
        pass

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Backend shutdown by user")
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise