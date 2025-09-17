Of course. Here is the provided information structured as a full, detailed Markdown guide suitable for an LLM.

---

# Guide: Implementing Real-Time Audio Transcription with the Speechmatics WebSocket API

This guide provides a comprehensive walkthrough for building a program that converts streaming audio to text using the Speechmatics Real-time WebSocket API. It covers everything from initial setup and basic transcription to advanced features like diarization and end-of-turn detection.

## 1. Core Concepts

Before writing code, it's important to understand the fundamental concepts of the Speechmatics Real-time API.

### 1.1. WebSocket API
The service uses a WebSocket connection for bi-directional communication. You send configuration messages and binary audio data to the server, and the server sends back transcription results and other events in real-time as JSON messages.

**Connection URL:** `wss://{region}.rt.speechmatics.com/v2` (e.g., `wss://eu2.rt.speechmatics.com/v2`)

### 1.2. Authentication
Access to the API is secured via an API key. This key must be included in your connection settings.

### 1.3. Transcript Types: Partials vs. Finals
The API can return two types of transcripts, which you can use together to balance speed and accuracy.

*   **Partial Transcripts**:
    *   Low-latency, near-instant feedback.
    *   The text can be revised and updated as the model processes more audio context.
    *   Ideal for responsive UI where immediate feedback is crucial.
    *   Must be enabled via the `enable_partials: true` setting.

*   **Final Transcripts**:
    *   The definitive, most accurate transcription result.
    *   Once a final transcript is sent, it is not updated.
    *   Words arrive incrementally after a configurable delay (`max_delay`). A longer delay allows the model more context, which can increase accuracy.
    *   Best for accurate, completed transcripts where a minor delay is acceptable.

## 2. Quickstart: Setup and Installation

### Step 2.1: Get an API Key
Create an API key from the Speechmatics web portal. This key will be used to authenticate your connection. Store this key securely.

### Step 2.2: Install the Python Library
This guide uses the official Speechmatics Python client. To handle audio input from a microphone, `PyAudio` is also required.

```bash
# Install the Speechmatics client
pip3 install speechmatics-python

# Install the library for microphone access
pip3 install pyaudio
```
> **Note for macOS (Apple Silicon):** You may need to install `portaudio` first.
> ```bash
> brew install portaudio
> pip3 install pyaudio
> ```

## 3. Implementing the Transcription Client

This section walks through the process of creating a Python application to stream audio and receive transcripts.

### Step 3.1: Initial Configuration and Client Setup
First, import the necessary libraries and set up the basic connection parameters.

```python
import speechmatics
from httpx import HTTPStatusError

# 1. Basic Configuration
API_KEY = "YOUR_API_KEY"  # Paste your API key here
LANGUAGE = "en"
CONNECTION_URL = "wss://eu2.rt.speechmatics.com/v2"

# 2. Create a transcription client
# This object will manage the WebSocket connection
ws_client = speechmatics.client.WebsocketClient(
    speechmatics.models.ConnectionSettings(
        url=CONNECTION_URL,
        auth_token=API_KEY,
    )
)
```

### Step 3.2: Handling Transcription Events
The client is event-driven. You must define and register handler functions to process messages received from the server.

```python
# Define a handler for partial transcripts
def handle_partial_transcript(msg):
    transcript = msg['metadata']['transcript']
    print(f"[Partial]: {transcript}")

# Define a handler for final transcripts
def handle_final_transcript(msg):
    transcript = msg['metadata']['transcript']
    print(f"[Final]:   {transcript}")

# Register the event handlers with the client
ws_client.add_event_handler(
    event_name=speechmatics.models.ServerMessageType.AddPartialTranscript,
    event_handler=handle_partial_transcript,
)

ws_client.add_event_handler(
    event_name=speechmatics.models.ServerMessageType.AddTranscript,
    event_handler=handle_final_transcript,
)
```

### Step 3.3: Configuring Audio Input
You must tell the API what format your audio stream is in. The recommended format is `raw` audio samples.

The configuration is passed to the `run_synchronously` method via an `AudioSettings` object.

```python
# Configure the audio format
# This must match the format of the audio you are sending.
audio_settings = speechmatics.models.AudioSettings(
    encoding='pcm_f32le',  # Other options: pcm_s16le, mulaw
    sample_rate=44100,     # e.g., 16000 for microphone, 44100 for web stream
    chunk_size=1024
)
```

### Step 3.4: Configuring Transcription Behavior
The `TranscriptionConfig` object controls how the API processes the audio and generates transcripts.

```python
# Configure transcription parameters
transcription_config = speechmatics.models.TranscriptionConfig(
    language=LANGUAGE,
    operating_point="enhanced",   # 'standard' or 'enhanced'
    enable_partials=True,         # Enable partial transcripts for low latency
    max_delay=2,                  # Delay in seconds for final transcripts (0.7 to 4)
)
```

### Step 3.5: Running the Transcription
With the configuration complete, you can start the transcription process by providing an audio stream.

#### Option A: Streaming from a URL
This is the simplest way to test the service.

```python
from urllib.request import urlopen

AUDIO_STREAM_URL = "https://media-ice.musicradio.com/LBCUKMP3"
audio_stream = urlopen(AUDIO_STREAM_URL)

print("Starting transcription from URL...")
try:
    ws_client.run_synchronously(
        stream=audio_stream, 
        transcription_config=transcription_config, 
        audio_settings=audio_settings
    )
except KeyboardInterrupt:
    print("\nTranscription stopped.")
except HTTPStatusError as e:
    if e.response.status_code == 401:
        print("ERROR: Invalid API key.")
    else:
        raise e
```

#### Option B: Streaming from a Microphone
This requires `PyAudio` and a helper class to manage the audio buffer between the microphone callback and the WebSocket client.

See the **Complete Code Example** section below for a full implementation.

## 4. Advanced Features & Configuration

You can customize the transcription output by modifying the `TranscriptionConfig` object.

### 4.1. Latency and Accuracy Tuning
You can balance latency and accuracy using `max_delay` and `max_delay_mode`.

*   `max_delay` (float, 0.7-4.0, default: 4.0): The time in seconds the model waits after a word is spoken before finalizing the transcript.
    *   **Low Latency (0.7 - 1.5s):** Ideal for real-time conversational AI. Results in a minor accuracy degradation (<5%).
    *   **Balanced (2.0s):** Recommended for most use cases like broadcast captioning. Minimal accuracy degradation (~1%).
    *   **High Accuracy (4.0s):** Equivalent to batch transcription accuracy. Use with `enable_partials` for a responsive UI.
*   `max_delay_mode` (string, 'fixed' or 'flexible', default: 'flexible'):
    *   `flexible`: Allows extra delay to correctly format entities like numbers, dates, and currencies (e.g., "thirty five" -> "35"). Recommended for most cases.
    *   `fixed`: Enforces a strict latency, which may result in less accurate formatting for complex entities (e.g., "thirty five" -> "30 five").

### 4.2. Speaker Diarization
Diarization separates speech by speaker. Enable it by setting the `diarization` property in `transcription_config`.

```python
# Example Diarization Config
transcription_config = speechmatics.models.TranscriptionConfig(
    language="en",
    diarization="speaker"  # Options: "speaker", "channel"
)
```
When enabled, each word in the transcript will have a `speaker` property (e.g., `"S1"`, `"S2"`).

**Diarization Modes:**
*   `speaker`: Identifies different speakers in a single audio stream based on their voice.
*   `channel`: Transcribes each audio channel separately, providing perfect separation when each speaker is on their own channel.

**Customization:**
You can further tune speaker diarization with `speaker_diarization_config`.

```python
# Example for tuning diarization
"transcription_config": {
    "language": "en",
    "diarization": "speaker",
    "speaker_diarization_config": {
      "speaker_sensitivity": 0.6,   # Value 0-1 (default 0.5). Higher value = more speakers.
      "max_speakers": 10,             # Value 2-100 (default 50).
      "prefer_current_speaker": True  # Reduces incorrect speaker switching.
    }
}
```

### 4.3. End-of-Turn Detection
This feature is critical for voice AI applications to know when a user has stopped speaking. It works by detecting a period of silence.

To enable it, set `end_of_utterance_silence_trigger` inside a `conversation_config` object.

```python
# Example End-of-Turn Config
conversation_config = speechmatics.models.ConversationConfig(
    end_of_utterance_silence_trigger=0.8 # Seconds of silence (0-2). Recommended: 0.5-0.8 for AI, 0.8-1.2 for dictation.
)

transcription_config = speechmatics.models.TranscriptionConfig(
    language="en",
    enable_partials=True,
    max_delay=1, # Should be greater than the silence trigger
    conversation_config=conversation_config
)
```
When a period of silence is detected, the server will send an `EndOfUtterance` message. You must register a handler for it:

```python
def handle_end_of_utterance(msg):
    print("--- End of Utterance Detected ---")

ws_client.add_event_handler(
    event_name=speechmatics.models.ServerMessageType.EndOfUtterance,
    event_handler=handle_end_of_utterance,
)
```

## 5. Complete Code Example: Microphone to Text for Voice AI

This example combines all the concepts into a complete program that transcribes audio from a microphone and uses end-of-turn detection, making it a solid foundation for a voice AI application.

```python
import speechmatics
import pyaudio
import asyncio

# --- Configuration ---
API_KEY = "YOUR_API_KEY"
LANGUAGE = "en"
CONNECTION_URL = "wss://eu2.rt.speechmatics.com/v2"

# --- Audio Parameters ---
SAMPLE_RATE = 16000
CHUNK_SIZE = 1024
FORMAT = pyaudio.paFloat32 # pcm_f32le

# Helper class to buffer audio data asynchronously
class AudioProcessor:
    def __init__(self):
        self.wave_data = bytearray()
        self.read_offset = 0

    async def read(self, chunk_size):
        while self.read_offset + chunk_size > len(self.wave_data):
            await asyncio.sleep(0.001)
        new_offset = self.read_offset + chunk_size
        data = self.wave_data[self.read_offset:new_offset]
        self.read_offset = new_offset
        return data

    def write_audio(self, data):
        self.wave_data.extend(data)

class RealtimeTranscriber:
    def __init__(self):
        self.audio_processor = AudioProcessor()
        self.p_audio = pyaudio.PyAudio()
        self.stream = None
        
        # 1. Create Speechmatics WebSocket client
        self.ws_client = speechmatics.client.WebsocketClient(
            speechmatics.models.ConnectionSettings(
                url=CONNECTION_URL, auth_token=API_KEY
            )
        )

        # 2. Set up event handlers
        self.ws_client.add_event_handler(
            speechmatics.models.ServerMessageType.AddPartialTranscript, self.handle_partial
        )
        self.ws_client.add_event_handler(
            speechmatics.models.ServerMessageType.AddTranscript, self.handle_final
        )
        self.ws_client.add_event_handler(
            speechmatics.models.ServerMessageType.EndOfUtterance, self.handle_eou
        )

    def handle_partial(self, msg):
        print(f"[Listening...]: {msg['metadata']['transcript']}")

    def handle_final(self, msg):
        print(f"[  Complete  ]: {msg['metadata']['transcript']}")

    def handle_eou(self, msg):
        print("🔚 End of utterance detected! Ready for AI response.")

    def stream_callback(self, in_data, frame_count, time_info, status):
        self.audio_processor.write_audio(in_data)
        return in_data, pyaudio.paContinue

    def start(self):
        try:
            # 3. Configure PyAudio stream
            self.stream = self.p_audio.open(
                format=FORMAT,
                channels=1,
                rate=SAMPLE_RATE,
                input=True,
                frames_per_buffer=CHUNK_SIZE,
                stream_callback=self.stream_callback,
            )

            # 4. Configure Speechmatics audio settings
            audio_settings = speechmatics.models.AudioSettings(
                encoding="pcm_f32le", sample_rate=SAMPLE_RATE, chunk_size=CHUNK_SIZE
            )

            # 5. Configure Speechmatics transcription with End-of-Utterance
            conversation_config = speechmatics.models.ConversationConfig(
                end_of_utterance_silence_trigger=0.75
            )
            transcription_config = speechmatics.models.TranscriptionConfig(
                language=LANGUAGE,
                operating_point="enhanced",
                enable_partials=True,
                max_delay=1.5,
                conversation_config=conversation_config,
            )

            print("🎤 Voice AI ready - start speaking! (Press Ctrl+C to stop)")
            
            # 6. Start transcription
            self.ws_client.run_synchronously(
                stream=self.audio_processor,
                transcription_config=transcription_config,
                audio_settings=audio_settings,
            )

        except KeyboardInterrupt:
            print("\n🛑 Stopping transcriber...")
        except Exception as e:
            print(f"An error occurred: {e}")
        finally:
            if self.stream:
                self.stream.stop_stream()
                self.stream.close()
            self.p_audio.terminate()

# --- Main execution ---
if __name__ == "__main__":
    transcriber = RealtimeTranscriber()
    transcriber.start()

```