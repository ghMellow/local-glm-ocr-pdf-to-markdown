# Dev Log — pdf-to-markdown

## 2026-06-06 — Modalità estrazione testo + batch multi-PDF

**Done:**
- Aggiunta dipendenza `pymupdf` (fitz) e helper `pdf_to_text_pages()` per estrarre il text layer senza modello.
- Selettore "Conversion mode" in sidebar: *Multimodal model (deep)* vs *Text extraction (fast)*; in text mode le impostazioni del modello (URL, model, DPI, chunking, prompt) sono `disabled`.
- File uploader condizionale: text mode → `accept_multiple_files=True` (solo PDF), model mode → singolo file (PDF + immagini).
- Conversione in loop sequenziale sui file; refactor del salvataggio in `persist_doc()`; display unificato via `st.session_state["last_docs"]` con `st.download_button` per documento.

**Problemi:**
- L'auto-download via JS scaricava un solo file: limitato al caso singolo documento, per il batch si usano i download button.
- Il linter VSCode segnala `fitz` non risolto: è un falso positivo (pacchetto presente nel venv poetry, non nell'env del linter).

**Lesson learned:**
- PyMuPDF apre da bytes con `fitz.open(stream=..., filetype="pdf")` e `page.get_text("text")` basta per PDF digitali; NON fa OCR su PDF scansionati (serve il modello multimodale).
- Il vincolo "1 file col modello / N file col testo" si esprime pulito a livello di uploader (`accept_multiple_files`), evitando controlli sparsi nel flusso.
