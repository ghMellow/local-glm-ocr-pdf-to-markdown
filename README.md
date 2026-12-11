# PDF to Markdown (Local GLM-OCR)

A local-only PDF-to-Markdown converter with a split-screen UI and real-time streaming output via Ollama's native `/api/generate` endpoint.

## Conversion modes

Pick a mode from the sidebar:

- **Multimodal model (deep)** — renders each page to an image and sends it to the local Ollama model (GLM-OCR). Handles scans, figures, and complex tables. The model is the bottleneck, so this mode accepts **one file at a time**.
- **Text extraction (fast)** — pulls the existing text layer with PyMuPDF, no model involved. Much faster, and lets you **upload several PDFs at once** (processed sequentially). Not suitable for scanned / image-only PDFs, which have no text layer to read.

## Privacy
All processing happens offline on your machine. In *multimodal model* mode the app sends page images only to your local Ollama instance at `http://localhost:11434`; *text extraction* mode stays fully in-process and makes no network calls.

## Prerequisites
- Python 3.10+
- Ollama installed and running
- GLM-OCR model pulled: `ollama pull glm-ocr:latest`
- Poppler for `pdf2image` (multimodal mode only)
  - macOS (Homebrew): `brew install poppler`
  - Linux (Debian/Ubuntu): `sudo apt-get install poppler-utils`
- PyMuPDF (text extraction mode) — installed automatically by `poetry install`

## Setup
```bash
poetry install
```

## Run
```bash
poetry run streamlit run app.py
```

## Ollama Quick Test
```bash
curl http://localhost:11434/api/generate -d '{"model":"glm-ocr:latest","prompt":"Hello","stream":false}'
```
