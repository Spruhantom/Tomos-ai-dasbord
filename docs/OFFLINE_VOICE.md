# Offline speech recognition

TomOS Voice Centre offers **Moonshine Tiny Streaming** as an on-device speech recognition option.

## Use it

1. Open **Voice centre**.
2. Under **Speech recognition mode**, choose **Moonshine · on-device offline**.
3. Press **Speak to TomOS** and allow microphone access.
4. Speak naturally. Partial text appears in the composer as the model recognises it.
5. Press **Stop offline listening**, review the transcript and send it when ready.

Browser speech recognition remains available as a separate option. Browser-provided recognition may use a remote speech service; Moonshine processes microphone audio on the device.

## First launch and offline use

The first launch downloads the English Tiny Streaming model assets from the Moonshine model CDN. The WebAssembly package caches model assets using the browser Cache API. Once the first download has completed, subsequent sessions can run without an internet connection, provided the browser cache has not been cleared.

The selected model is Tiny Streaming (34 million parameters), a lower-resource option than Moonshine's Small and Medium Streaming models. Model download progress is shown in the Voice Centre.

## Browser and hosting requirements

The default Moonshine WebAssembly build uses SIMD and multithreading. It requires a secure context and cross-origin isolation:

- `Cross-Origin-Opener-Policy: same-origin`
- `Cross-Origin-Embedder-Policy: require-corp`

The Vite development and preview servers set these headers. The `frontend/public/_headers` file provides the same headers for static hosts that support the `_headers` convention (including Cloudflare Pages and Netlify). Other production hosts must be configured to send both headers on the app's HTML responses and relevant assets.

If the page is not cross-origin isolated, TomOS explains the requirement and does not start the offline microphone. Use HTTPS in production or localhost during development. Microphone permission is required.

## Privacy and limitations

- Audio is processed locally by Moonshine; TomOS does not upload microphone audio to the Moonshine model CDN or an inference server.
- The first model download requires an internet connection. Model files are cached by the browser and can be removed when browser site data is cleared.
- The model is English-only in this configuration.
- This is local speech-to-text. The existing browser speech synthesis remains separate; managed offline Piper text-to-speech is still planned.
- Real-device microphone and offline-cache testing is still required across supported browsers and Linux desktop webviews.

## Upstream

- [Moonshine Voice WebAssembly package](https://www.npmjs.com/package/@moonshine-ai/moonshine-wasm) — version 0.1.6, MIT licence.
- [Moonshine Web quickstart](https://moonshine-voice.readthedocs.io/en/latest/quickstart/)
- [Moonshine model architectures and accuracy](https://moonshine-voice.readthedocs.io/en/stable/models/available-models/)
