# Piper offline text-to-speech

TomOS can use the Piper command-line runtime to generate spoken replies locally. Speech text is sent only to the configured TomOS backend, which invokes Piper on the same host and returns a WAV file to the browser.

## Install the optional runtime

The Linux one-command installer can install the Piper runtime and request the default verified British English voice automatically. See [Linux installation](INSTALL_LINUX.md).

From the repository root, activate the backend virtual environment and install the optional extra:

\`\`\`bash
cd backend
pip install -e ".[piper]"
\`\`\`

The backend looks for the \`piper\` executable on \`PATH\`. If it is installed elsewhere, set \`TOMOS_PIPER_BIN\` to its absolute executable path before starting the API.

## Install a voice

Open **Voice centre → Speech output engine → Piper**. The **Available Piper voices** catalogue currently includes the British English Alan medium voice. Select **Download voice** to start the download. TomOS shows progress while it retrieves the model and matching JSON configuration, verifies their published checksums, validates the configuration, and installs the pair into the local voice directory. The catalogue refreshes automatically and the voice becomes selectable when installation completes.

The catalogue is intentionally allow-listed and pinned to a reviewed upstream revision; the UI does not accept arbitrary model URLs. The ONNX model is verified with its published SHA-256 digest and its configuration file with the upstream-published MD5 digest. HTTPS redirects are restricted to Hugging Face delivery hosts. The installer stages both files and only exposes the voice after the pair has passed verification.

You can remove a catalogue voice with **Remove voice**. Manually installed voice files remain untouched.

For manual installation, create the default directory:

\`\`\`bash
mkdir -p ~/.local/share/tomos-ai-command-centre/voices/piper
\`\`\`

Download the matching \`.onnx\` and \`.onnx.json\` files from the [Piper voices repository](https://huggingface.co/rhasspy/piper-voices) into that directory. TomOS discovers valid model/config pairs recursively.

You can choose a different location with \`TOMOS_PIPER_VOICE_DIR\`. The directory is scanned recursively.

## Use it

1. Open **Voice centre**.
2. Set **Speech output engine** to **Piper · local offline voice**.
3. Choose an installed voice.
4. Enable **Voice replies** to speak assistant responses, or use **Preview offline Piper voice** to test it.

The speaking-speed control maps to Piper's length scale. Pitch is not exposed for Piper because it is not a supported equivalent to the browser speech pitch setting.

## API

- \`GET /api/voice/piper/voices\` lists installed voice/config pairs and reports runtime availability.
- \`POST /api/voice/piper/speak\` accepts \`{"text":"Hello","voice_id":"en/en_GB/alan/medium/en_GB-alan-medium","length_scale":1.0}\` and returns \`audio/wav\`.

Speech input and Moonshine recognition are separate and continue to work as before.

## Security and limitations

- Piper is launched with an argument list (not through a shell), a 120-second timeout and a 5,000-character input limit.
- The API accepts only IDs from the installed voice catalogue; callers cannot submit arbitrary model file paths.
- Voice files are trusted local executable model inputs. Install them only from sources you trust.
- Piper must be installed on the same machine/container as the TomOS backend. Installing it on a separate browser device does not make it available to the backend.
- The managed catalogue currently offers a small curated set; broader multilingual catalogue coverage can be added after reviewing each model's pinned upstream checksums and licence.
- Review Piper's licence and the licence of each voice model before redistributing TomOS bundles containing them.
