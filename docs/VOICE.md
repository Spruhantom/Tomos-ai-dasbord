# Offline voice-to-text modules

TomOS AI Command Centre lists optional free/open-source speech recognition engines. Downloads are provided by their upstream maintainers; models are not bundled with TomOS.

## Recommended: Moonshine Voice — Tiny Streaming (English)

- On-device English speech recognition with streaming partial results.
- Tiny Streaming model: 34 million parameters.
- MIT-licensed runtime and English model.
- Python package: `pip install moonshine-voice`.
- Project: https://github.com/moonshine-ai/moonshine
- Documentation: https://moonshine-voice.readthedocs.io/

The Python package manages model acquisition; select the English streaming architecture when configuring the transcriber. Confirm the current API and platform prerequisites in upstream documentation before wiring it into the live microphone path.

## Whisper.cpp — Tiny

- Approximately 75 MiB model file.
- Multilingual, suitable when more than English is needed.
- Download: https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.bin
- Runtime: https://github.com/ggml-org/whisper.cpp
- Model listing and sizes: https://github.com/ggml-org/whisper.cpp/blob/master/models/README.md

Whisper Tiny is not a streaming-first model; the live interface should process audio in chunks or after utterance capture.

## VOSK — Small English (US)

- Approximately 40 MB compressed model.
- Lightweight offline CPU recognition, with a streaming API.
- Model: https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
- Model licence: Apache 2.0.
- Runtime: https://github.com/alphacep/vosk-api

This small English model is US English. Do not present it as a British English model. Check the official model catalogue for current language coverage and model terms: https://alphacephei.com/vosk/models

## Current integration status

The Models & Providers page currently provides upstream download/install links and size/licence notes. These options are not yet wired into the Voice Centre's live transcription pipeline. The next milestone is a selectable local runtime, model installation/status management, and streaming transcript events. Microphone audio should remain local when one of these local engines is selected.


## Local text-to-speech (spoken JARVIS replies)

The Voice Centre provides a **JARVIS — British Executive** speech profile using the browser/operating-system speech synthesis voices. It includes voice selection, a preview phrase, speaking-rate and pitch controls. The selected voice and settings are saved in browser local storage. This path is free and has no per-request API billing, but available voices and offline behaviour depend on the host browser and operating system.

### Downloadable Piper British English voice

Piper is an open-source local neural text-to-speech engine. The Voice Centre links to the British English Alan medium voice files:

- Voice model: https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/en_GB-alan-medium.onnx?download=true
- Model configuration: https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/en_GB-alan-medium.onnx.json?download=true
- Piper runtime and installation instructions: https://github.com/OHF-Voice/piper1-gpl
- Python package installation: `pip install piper-tts`

The runtime and voice model must be installed separately. Check the upstream runtime and individual voice model licence notices before redistribution. Downloading the voice files does not currently register Piper with TomOS playback.

### Current integration boundary

AI replies use the selected browser speech voice when speech replies are enabled. Piper is currently an optional external download, not an active backend engine. A later integration should add verified downloads, progress and storage management, runtime detection, local audio generation and a fallback to browser speech synthesis. No audio should be sent to a cloud service for local playback.
