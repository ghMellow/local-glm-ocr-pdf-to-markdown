# PDF to Markdown (Local GLM-OCR)

A local-only PDF-to-Markdown converter with a split-screen UI and real-time streaming output via Ollama's native `/api/generate` endpoint.

## Privacy
All processing happens offline on your machine. The app sends page images only to your local Ollama instance at `http://localhost:11434`.

## Prerequisites
- Python 3.10+
- Ollama installed and running
- GLM-OCR model pulled: `ollama pull glm-ocr:latest`
- Poppler for `pdf2image`
  - macOS (Homebrew): `brew install poppler`
  - Linux (Debian/Ubuntu): `sudo apt-get install poppler-utils`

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
