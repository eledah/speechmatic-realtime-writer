# Windows Dictation Assistant (Farsi) — Implementation Plan

This document outlines a phased plan to build a Windows dictation assistant that:
- Starts recording with a global hotkey (e.g., Ctrl+D).
- Streams microphone audio to Speechmatics Real-time API.
- Types the recognized Persian (Farsi) text into the currently focused textbox, piece by piece, with minimal latency.

References into the official guide are included for concrete implementation details: [GUIDE.md](GUIDE.md). Specific constructs are referenced inline, e.g., [python.WebsocketClient()](GUIDE.md:75), [python.AudioSettings()](GUIDE.md:117), [python.TranscriptionConfig()](GUIDE.md:129), [python.ConversationConfig()](GUIDE.md:224), [python.ServerMessageType.AddPartialTranscript()](GUIDE.md:99), [python.ServerMessageType.AddTranscript()](GUIDE.md:104), [python.ServerMessageType.EndOfUtterance()](GUIDE.md:242), [python.run_synchronously()](GUIDE.md:151).



## 1) Goals and Success Criteria

- Ultra-fast Persian dictation with low-latency partials and high-accuracy finals.
- Global hotkey to toggle capture anywhere in Windows.
- Robust text insertion into any focused textbox (edit controls, editors, browsers), including RTL behavior for Persian.
- Non-intrusive, minimal UI with an optional overlay and a system tray controller.
- Private by design: audio only streams to Speechmatics; no unnecessary local storage.
- Easy install and auto-start on login.

Success criteria:
- Pressing Ctrl+D opens a minimal overlay and begins live dictation within 250–700 ms to first partial.
- Continuous “live typing” with partials; stable commits on end-of-utterance.
- Works across common apps (Notepad, Word, VS Code, browsers’ input fields).



## 2) Architecture Overview

High-level flow:
1. User presses global hotkey (Ctrl+D).
2. UI toggles “active dictation” (overlay + tray state).
3. Backend opens microphone, streams to Speechmatics over WebSocket, and receives partial/final transcripts.
4. A “typing engine” computes diffs and injects only the new characters (and backspaces on corrections) into the focused control.
5. On end-of-utterance, it finalizes the segment (adds punctuation/space as needed).

Key components:
- Backend service (Python) for Speechmatics streaming and transcription logic.
- Frontend app (Windows-native UI) for hotkey, overlay/tray UX, and reliable keyboard/text injection.
- Local IPC (localhost WebSocket or named pipe) to control backend and receive progress/telemetry if needed.



## 3) Core Technology Choices

Primary recommendation (Windows-first, most polished):
- UI: WinUI 3 (.NET 8, Windows App SDK) or WPF for stability and native look & feel.
- Global hotkey/injection: Native Windows APIs for robustness.
- Backend: Python microservice using Speechmatics client library.

Why:
- WinUI/WPF yields a professional Windows UX, smooth overlays, and reliable global hotkeys and text insertion.
- Python backend remains close to the official guide and accelerates Speechmatics integration.

Viable alternatives (if you prefer web tooling or cross-platform UI):
- Electron (JS/TS): Mature ecosystem, global shortcuts, overlay windows; pair with native modules for injection.
- Tauri (Rust + JS): Lightweight footprint, strong system access via Rust; requires more systems programming.
- Qt/PySide6 (Python): Good native widgets and RTL support, but global hotkey/text injection is more reliable via Windows APIs (C# or Rust).



## 4) Speechmatics Integration (Backend, Python)

Implement with the official client and patterns from the guide:
- WebSocket endpoint: [GUIDE.md](GUIDE.md:16)
- Authentication key: [GUIDE.md](GUIDE.md:18)
- Client setup: [python.WebsocketClient()](GUIDE.md:75)
- Event handlers for partial/final: [python.ServerMessageType.AddPartialTranscript()](GUIDE.md:99), [python.ServerMessageType.AddTranscript()](GUIDE.md:104)
- Audio input configuration: [python.AudioSettings()](GUIDE.md:117)
- Transcription configuration: [python.TranscriptionConfig()](GUIDE.md:129)
- End-of-utterance: [python.ConversationConfig()](GUIDE.md:224), handler [python.ServerMessageType.EndOfUtterance()](GUIDE.md:242)
- End-to-end example: [GUIDE.md](GUIDE.md:248)

Notes for Persian:
- Set language to Persian (Farsi), e.g. language="fa" in [python.TranscriptionConfig()](GUIDE.md:129). Verify the exact language code in your Speechmatics account for Persian (fa/fa-IR) before release.
- Use partials for responsiveness and a balanced `max_delay` for accuracy ([GUIDE.md](GUIDE.md:174) for tuning).
- Prefer `max_delay_mode = flexible` for better formatting (numbers, dates) in Persian if supported ([GUIDE.md](GUIDE.md:181)).



## 5) Live Typing and Correction Strategy

Typing engine behavior:
- Maintain `prev_partial` and `committed_text`.
- On new partial P:
  - Compute longest common prefix with `prev_partial`.
  - If P extends the old partial, type the new suffix only.
  - If P retracts/corrects (shorter), send backspaces for the trailing delta, then type the new suffix from the prefix.
- On final F:
  - Ensure typed text matches F.
  - Optionally add a trailing space or newline to separate utterances.

Why this works:
- Mirrors Speechmatics’ partial revisions with minimal on-screen flicker.
- Keeps text in sync across apps without replacing entire fields or breaking undo stacks.

RTL and Persian specifics:
- Windows text fields handle Persian shaping and RTL; keystroke injection preserves expected behavior.
- Offer a toggle for “Persian digits” (۰۱۲۳۴۵۶۷۸۹) versus Latin digits (0123456789). Convert digits post-receipt but pre-typing.
- Optionally inject a Right-to-Left Mark (RLM, U+200F) at segment start in fields that fail to auto-detect RTL.



## 6) Global Hotkey, Overlay, and Text Injection (Frontend)

- Global hotkey (Ctrl+D) toggles dictation.
- Small, centered overlay shows:
  - Live waveform or simple “Listening…” indicator.
  - Short partial text preview (optional).
  - Status icons (network, E2E/EOU, errors).
- System tray icon with menu:
  - Start/Stop dictation
  - Preferences (language, operating point, partials/finals, digit mode)
  - Exit

Text injection options (Windows):
- Primary: Send synthetic keystrokes (fast, universal).
- Fallback for structured editors: Paste pipeline (copy the delta to clipboard, send Ctrl+V) when keystrokes are blocked.
- Advanced: UI Automation insertions when supported (requires per-app logic; optional).



## 7) IPC Between UI and Backend

Use a simple localhost protocol:
- UI → Backend:
  - POST/WS: /start (params: language, operating_point, partials on/off, max_delay, digit mode)
  - POST/WS: /stop
- Backend → UI (optional for overlay):
  - Live events: state changes, errors, current partial, EOU, final.
- If live events are not needed in overlay, UI can remain “thin” and let backend handle typing directly. Otherwise, UI can subscribe for display while typing is still performed by the backend.



## 8) Installation, Packaging, and Startup

- Backend (Python): Package with PyInstaller or Nuitka into a single EXE; run as a background process started by UI or as a user-level service.
- UI (WinUI/WPF): Package as MSIX or MSI. First-run starts backend and stores API key securely (Windows Credential Manager).
- Auto-start on login: Optional toggle in settings.

Security:
- Do not embed API key in UI binaries.
- Store the key in Windows Credential Manager or encrypted at rest in user scope.
- Backend reads the key from secure storage on startup.



## 9) Phased Delivery Plan

Phase 0 — Foundation (Design & Scaffolding)
- [x] Define repo layout (see Section 10).
- [x] Confirm Persian language code in Speechmatics.
- [x] Decide UI stack (recommend WinUI 3/WPF).

Phase 1 — Backend MVP (Microphone → Speechmatics → Console)
- [x] Implement Speechmatics client: [python.WebsocketClient()](GUIDE.md:75), [python.run_synchronously()](GUIDE.md:151).
- [x] Handle partial/final events: [python.ServerMessageType.AddPartialTranscript()](GUIDE.md:99), [python.ServerMessageType.AddTranscript()](GUIDE.md:104).
- [x] Local microphone capture using the pattern from [GUIDE.md](GUIDE.md:262) and [GUIDE.md](GUIDE.md:320) or simpler PyAudio loop ([GUIDE.md](GUIDE.md:253)).
- [x] Hardcode language="fa" for early tests.
- [x] Acceptance: prints Persian partials/finals in console.

Phase 2 — Text Injection Prototype (Backend-only)
- [x] Implement keystroke injection routine and the diff algorithm.
- [x] Start/stop via simple CLI or keyboard hook for tests (temporary).
- [x] Acceptance: partials appear in the focused Notepad window live.

Phase 3 — Frontend Hotkey + Overlay
- [x] Create WinUI/WPF shell with tray icon, overlay, and hotkey.
- [x] Wire UI → Backend control (start/stop).
- [x] Acceptance: Ctrl+D shows overlay, toggles backend; backend types into focused control.

Phase 4 — UX Hardening & RTL Excellence
- [ ] Add user settings: language, partials on/off, max_delay, digit mode, auto-space, hotkey remapping.
- [ ] Add end-of-utterance sound cue and visual marker.
- [ ] Ensure digit conversion, optional RLM insertion, and punctuation heuristics.
- [ ] Acceptance: smooth experience across Notepad, Word, VS Code, Chrome/Edge inputs.

Phase 5 — Packaging & Security
- [ ] Package backend EXE and UI installer.
- [ ] Secure API key entry and storage.
- [ ] Auto-start option and crash-restart.
- [ ] Acceptance: single installer sets up the full solution.
- [x] EXE reads API key only from external config.json (no .env in packaged mode)

Phase 6 — QA, Logs, and Telemetry
- [ ] Logs: rotating files, redacting PII.
- [ ] E2E tests for diff algorithm and regression tests for common editors.
- [ ] Acceptance: stability over long sessions, clean CPU/RAM footprint.

Phase 7 — Enhancements (Optional)
- [ ] Inline overlay captions and rich formatting preview.
- [ ] Domain-specific numerals/units normalization.
- [ ] Voice commands (e.g., “نقطه”, “ویرگول”, “پاراگراف جدید”) to insert punctuation/newlines.



## 10) Repository Layout

- backend/
  - speechmatics_service.py (real-time client, events, typing bridge)
  - audio.py (microphone capture abstraction)
  - injection.py (keystroke and clipboard/paste fallback)
  - config.py (settings, credential access)
  - ipc.py (local HTTP/WS control endpoints)
  - tests/
- ui/
  - WindowsApp (WinUI/WPF project)
  - Hotkey, overlay, tray, settings UI
  - IPC client
- docs/
  - PLAN.md (this document)
  - GUIDE.md (from vendor)
- tools/
  - build scripts (packaging, signing)



## 11) Implementation Notes and Best Practices

Speechmatics specifics:
- Use partials for responsiveness ([python.TranscriptionConfig()](GUIDE.md:129) with enable_partials=True).
- Balance latency/accuracy via max_delay and flexible mode ([GUIDE.md](GUIDE.md:174)).
- End-of-utterance detection improves natural segmentation ([python.ConversationConfig()](GUIDE.md:224), handler [python.ServerMessageType.EndOfUtterance()](GUIDE.md:242)).

Audio capture:
- Prefer 16 kHz mono, float32 or s16le; align with [python.AudioSettings()](GUIDE.md:117).
- If PyAudio wheels are problematic on Windows, consider sounddevice as a fallback.

Typing engine:
- Keep the caret where the user typed; do not move focus.
- Avoid clipboard unless blocked; clipboard paste can overwrite user content when selection exists.

Persian language fidelity:
- Provide toggle for converting Latin digits to Persian digits before typing.
- Handle punctuation verbal commands (mapping “ویرگول” → “,”, “نقطه” → “.”, etc.) with a post-processor.
- Optionally auto-insert ZWNJ (U+200C) in common Persian compounds if desired (advanced).

Resilience:
- Automatic reconnect on transient network issues.
- Backoff policy for Speechmatics WebSocket reconnection.
- Guard against multiple active sessions; serialize start/stop.

Privacy:
- No audio stored on disk.
- Only stream to Speechmatics; redact logs; include a clear privacy note in settings.



## 12) Tooling and Library Suggestions

Backend (Python):
- speechmatics-python per install steps [GUIDE.md](GUIDE.md:45)
- PyAudio per [GUIDE.md](GUIDE.md:49) or sounddevice as fallback
- httpx/websockets if building custom IPC
- pydantic for config validation
- pywin32 or ctypes for Windows SendInput if doing injection from Python (optional if UI handles injection)

Frontend (Windows, recommended):
- WinUI 3 (.NET 8, Windows App SDK) or WPF (.NET 8) for a polished native UX
- System tray APIs, hotkey via Windows APIs, and SendInput for injection
- JSON config and local IPC client (System.Net.Http or WebSocket)

Alternatives:
- Electron: globalShortcut, overlay BrowserWindow, injection via node-ffi or robotjs/nut.js
- Tauri: lightweight, Rust side for hotkey/injection, JS frontend for UI
- Qt/PySide6: strong widgets and RTL; supplement with native Windows calls for hotkey/injection

Packaging:
- Backend: PyInstaller/Nuitka single-file EXE
- UI: MSIX or MSI; auto-start on login setting



## 13) Direct Pointers to the Official Guide

- Connection URL and WebSocket basics: [GUIDE.md](GUIDE.md:13), [GUIDE.md](GUIDE.md:16)
- Authentication/API key: [GUIDE.md](GUIDE.md:18), [GUIDE.md](GUIDE.md:38)
- Client setup and events:
  - [python.WebsocketClient()](GUIDE.md:75)
  - [python.ServerMessageType.AddPartialTranscript()](GUIDE.md:99)
  - [python.ServerMessageType.AddTranscript()](GUIDE.md:104)
- Audio settings and transcription behavior:
  - [python.AudioSettings()](GUIDE.md:117)
  - [python.TranscriptionConfig()](GUIDE.md:129)
  - Latency/accuracy tuning: [GUIDE.md](GUIDE.md:174)
- End-of-utterance:
  - [python.ConversationConfig()](GUIDE.md:224)
  - [python.ServerMessageType.EndOfUtterance()](GUIDE.md:242)
- Complete working example: [GUIDE.md](GUIDE.md:248)



## 14) Next Step

- Phases 1-3 completed: Backend MVP, Text Injection Prototype, and Frontend Hotkey + Overlay are now functional.
- Proceed to Phase 4: UX Hardening & RTL Excellence (add user settings, sound cues, digit conversion, etc.).
- Test across common apps (Notepad, Word, VS Code, browsers) to ensure smooth experience.


## 15) Suggestions and Next Improvements

- Security and Key Management
  - Move API key out of config.json into Windows Credential Manager and load it at runtime; keep config.json only for non-secrets (e.g., hotkey). Provide a small “first run” UI to capture and store the key securely. Wire through [python.load_api_key()](backend.py:416) to prefer secure storage, and deprecate file-based secrets.
  - Add an optional passphrase-protected DPAPI fallback for environments without Credential Manager access.

- Packaging, Updates, and Signing
  - Code-sign the exe with a trusted certificate to avoid SmartScreen friction; integrate signing into CI after the PyInstaller step produced by [python.build_exe()](packager.py:39).
  - Add an auto-update channel (e.g., WinSparkle or custom updater) with release notes and delta updates.
  - Provide MSIX/MSI installer with Start-on-Login option and clean uninstall.

- Hotkey and UX
  - Add a Preferences dialog to edit hotkey, language, partials, digit mode, and latency settings at runtime, persisting to config.json.
  - Implement Push-to-Talk (PTT) mode in addition to toggle, with long-press/hold behavior handled in [python.DictationApp.setup_hotkey()](ui.py:475).
  - Detect hotkey conflicts and offer alternatives automatically.

- Typing Engine and Text Fidelity
  - Upgrade the typing engine to a diff strategy with minimal backspaces (LCS-based), guarding caret position and selection. Current injection path is centered in [python.DictationApp.type_text_unicode()](ui.py:359); add a keystroke-first path with clipboard fallback per app profile.
  - Add punctuation and digit normalization pipeline (Latin↔Persian digits, verbal punctuation mapping).

- Audio Robustness and Latency
  - Add device picker and resilient fallback from PyAudio to sounddevice/Wasapi; expose in settings.
  - Consider noise suppression (RNNoise/RTCNS) and AGC to improve accuracy under noisy conditions.
  - Tune chunk size and buffering in [python.RealtimeTranscriber._runner()](backend.py:127) for consistent time-to-first-token.

- Reliability and Recovery
  - Add a watchdog to restart the backend if it stalls; UI already supervises via tray. Confirm graceful shutdowns across crashes.
  - Strengthen backoff/retry and transient error handling in IPC paths [python.IPCServer._handle_message()](backend.py:335) and reconnection strategy in UI.

- Observability and Logs
  - Switch logs to RotatingFileHandler with size/time rotation; redact transcripts by default. Centralize log level control via config.
  - Add simple metrics (time to first token, finalization latency, error counts) to a local dashboard or log.

- Privacy Controls
  - Provide an obvious privacy panel describing what is sent and what is not; add an option to locally disable logging of recognized text.

- Testing and CI
  - Add E2E UI automation tests (e.g., pywinauto/WinAppDriver) validating typing into Notepad/Word/VSCode.
  - Unit tests for the delta-typing algorithm and IPC protocol; set up CI with pinned dependencies and a constraints/lock file.

- Internationalization and Accessibility
  - Multi-language UI with Persian-first defaults; right-to-left friendly overlay.
  - Screen-reader labels and high-contrast tray icons for accessibility.

- Configuration Model
  - Introduce a typed config with validation (pydantic) and schema migration. Surface config state in a tray “About/Diagnostics” pane.
