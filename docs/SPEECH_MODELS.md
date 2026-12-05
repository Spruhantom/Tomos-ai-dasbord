# Offline speech-to-text model options

TomOS AI Command Centre exposes optional upstream downloads in **Models & Providers → Offline speech-to-text downloads**.

These are speech-recognition model weights, not conversational LLMs. They are free to download and are intended to run locally. The current download catalogue does not yet install or activate either engine in JARVIS; runtime packaging, model verification, lifecycle controls and microphone streaming integration are follow-up work.

## Recommended options

| Model | Approximate model size | Recognition mode | Notes |
|---|---:|---|---|
| Sherpa-ONNX Zipformer English 20M | 44 MB of model files | Streaming | Best fit for live partial transcripts while speaking; English-only |
| Vosk small English (US) 0.15 | 40 MB archive | Online/continuous | Lightweight CPU model; Vosk small models typically use about 300 MB RAM at runtime |

### Sherpa-ONNX Zipformer English 20M

- Upstream archive: https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-en-20M-2023-02-17.tar.bz2
- Documentation: https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-transducer/zipformer-transducer-models.html
- Small 20-million-parameter streaming model. The upstream documentation identifies it as English-only and lists the int8 encoder at about 41 MB, plus a small decoder and joiner.
- Requires the Sherpa-ONNX runtime and its model files; downloading the archive alone is not an installed engine.
- Check the upstream model and runtime licence notices before redistributing model files in a TomOS installer.

### Vosk small English (US) 0.15

- Upstream archive: https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
- Model catalogue: https://alphacephei.com/vosk/models
- Listed by Vosk at 40 MB, Apache 2.0. Vosk describes small models as suitable for desktop/mobile use and gives a typical runtime memory requirement of around 300 MB.
- This is a US English model, not a UK English-specific model. Test with British accents and vocabulary before making it the default for en-GB users.
- Vosk is a simpler lightweight alternative for continuous dictation, but Sherpa Zipformer is the preferred first integration target when live partial text is the priority.

## Integration requirements

Before enabling either model as an active JARVIS engine:

1. Download from a fixed upstream release URL and verify the archive with a pinned SHA-256 checksum.
2. Extract only expected files into an application-managed speech-model directory; reject path traversal and unexpected archive contents.
3. Show download progress, installed size, model version, licence and a delete/uninstall action.
4. Keep the existing browser speech recognition as a fallback.
5. Add a streaming microphone transport and partial/final transcript events, with explicit microphone permission and a visible stop control.
6. Test CPU use, memory, latency, recognition quality and en-GB accent performance on supported Linux and Windows hardware.

## Privacy

Local recognition should process microphone audio on the user's device. Do not send captured audio to cloud providers. Any future remote transcription provider must be a separate, explicit opt-in.
