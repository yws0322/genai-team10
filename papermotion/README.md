# PaperMotion app

The frontend lives in `frontend/app/`, the PDF analysis and storyboard API in
`backend/`, and the Remotion renderer in `animation/`.

## Local setup

On Linux, install Python 3 with venv support and Chrome or Chromium. From this
directory, run the setup script to install dependencies, bundle the renderer,
and download the public DDIM sample.

```bash
bash scripts/setup.sh
cp .env.example .env
chmod 600 .env
bash scripts/start.sh
```

Open http://127.0.0.1:8741/ and choose **Use sample** to try the DDIM PDF.
Local extraction and scientific rendering work without a Claude API key or GPU.
Stop the local services with `bash scripts/stop.sh`.

To use Claude, edit your private `.env`, set `ANTHROPIC_API_KEY` and change
`LLM_PROVIDER` to `claude`. Restart the app, upload a PDF, and choose
**Generate animated video**. The app applies its configured spending limits.
Keep `.env` and the runtime `storage/` directory private.

After changing Remotion components, rebuild the renderer with
`PATH="$PWD/.tools/bin:$PATH" node animation/render.mjs --bundle`.
See [guided generation notes](EDIT.md) for details on the storyboard and equation clips.
