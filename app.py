import base64
import io
import json
from pathlib import Path
from typing import List

import fitz  # PyMuPDF
import requests
import streamlit as st
from pdf2image import convert_from_bytes
from PIL import Image

# Privacy note: all processing happens locally; images are sent only to the local Ollama instance.

DEFAULT_OLLAMA_URL = "http://localhost:11434/api/generate"
DEFAULT_MODEL = "glm-ocr:latest"
DEFAULT_DPI = 200
OUTPUT_DIR = Path("outputs")


def pdf_to_images(pdf_bytes: bytes, dpi: int) -> List[Image.Image]:
    return convert_from_bytes(pdf_bytes, dpi=dpi)


def pdf_to_text_pages(pdf_bytes: bytes) -> List[str]:
    """Extract plain text per page with PyMuPDF (no model, fast).

    Suitable for digital PDFs whose text layer is already selectable; it does
    not OCR scanned/image-only pages.
    """
    pages: List[str] = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for page in doc:
            pages.append(page.get_text("text").strip())
    return pages


def image_to_base64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def image_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def split_image_with_overlap(
    img: Image.Image, chunk_width: int, chunk_height: int, overlap: int
) -> List[Image.Image]:
    img_w, img_h = img.size
    step_x = max(1, chunk_width - overlap)
    step_y = max(1, chunk_height - overlap)

    xs = list(range(0, img_w, step_x)) if img_w > chunk_width else [0]
    ys = list(range(0, img_h, step_y)) if img_h > chunk_height else [0]

    chunks: List[Image.Image] = []
    for y in ys:
        for x in xs:
            right = min(x + chunk_width, img_w)
            bottom = min(y + chunk_height, img_h)
            chunks.append(img.crop((x, y, right, bottom)))
    return chunks


def ensure_output_dir() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def save_doc_bundle(name: str, pages: List[str], full_md: str) -> Path:
    ensure_output_dir()
    doc_path = OUTPUT_DIR / f"{Path(name).stem}.json"
    doc_path.write_text(
        json.dumps({"name": name, "pages": pages, "full_md": full_md}, ensure_ascii=True),
        encoding="utf-8",
    )
    return doc_path


def load_doc_bundle(doc_path: Path) -> dict:
    return json.loads(doc_path.read_text(encoding="utf-8"))


def truncate_title(title: str, max_len: int = 38) -> str:
    if len(title) <= max_len:
        return title
    return f"{title[: max_len - 1]}…"


def build_saved_index() -> List[dict]:
    ensure_output_dir()
    items: List[dict] = []
    for md_path in OUTPUT_DIR.glob("*.md"):
        doc_path = OUTPUT_DIR / f"{md_path.stem}.json"
        if not doc_path.exists():
            full_md = md_path.read_text(encoding="utf-8")
            doc_path = save_doc_bundle(md_path.name, [full_md], full_md)
        items.append({"name": md_path.name, "path": str(md_path), "doc_path": str(doc_path)})
    items.sort(key=lambda item: Path(item["path"]).stat().st_mtime, reverse=True)
    return items


def stream_ollama_markdown(
    ollama_url: str,
    model: str,
    image_b64: str,
    prompt: str,
):
    payload = {
        "model": model,
        "prompt": prompt,
        "images": [image_b64],
        "stream": True,
    }

    with requests.post(ollama_url, json=payload, stream=True, timeout=300) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines(decode_unicode=True):
            if not line:
                continue
            data = json.loads(line)
            if data.get("done"):
                break
            token = data.get("response", "")
            if token:
                yield token


def persist_doc(uploaded_name: str, markdown_pages: List[str], page_images: List[bytes]):
    """Write the .md + .json bundle and register it in the saved index.

    Returns (output_name, full_md, doc). doc is None when there is no output.
    """
    final_md = "\n\n".join(markdown_pages).strip()
    if not final_md:
        return None, "", None

    ensure_output_dir()
    output_name = Path(uploaded_name).with_suffix(".md").name
    output_path = OUTPUT_DIR / output_name
    output_path.write_text(final_md, encoding="utf-8")
    doc_path = save_doc_bundle(output_name, markdown_pages, final_md)

    existing = st.session_state.get("converted_files", [])
    existing = [item for item in existing if item["name"] != output_name]
    existing.insert(0, {"name": output_name, "path": str(output_path), "doc_path": str(doc_path)})
    st.session_state["converted_files"] = existing

    doc = {
        "name": output_name,
        "pages": markdown_pages,
        "images": page_images,
        "full_md": final_md,
    }
    return output_name, final_md, doc


def main() -> None:
    st.set_page_config(page_title="PDF / Image to Markdown (Local)", layout="wide")
    if "converted_files" not in st.session_state:
        st.session_state["converted_files"] = build_saved_index()
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;600&family=Source+Code+Pro:wght@400;600&display=swap');
        html, body, .stApp {
            font-family: "Space Grotesk", system-ui, -apple-system, sans-serif;
            line-height: 1.4;
        }
        .app-root {
            background: radial-gradient(1200px 400px at 10% -10%, #f1f6ff 0%, #ffffff 60%);
        }
        .section-divider {
            border-top: 2px solid #e6ecf5;
            margin: 1.5rem 0;
        }
        .page-title {
            font-weight: 600;
            letter-spacing: 0.2px;
        }
        .stButton > button,
        .stDownloadButton > button,
        .stFileUploader label,
        button[title="Open navigation"],
        button[title="Close navigation"],
        button[title="More"] {
            line-height: 1.2;
        }
        .stFileUploader label {
            padding-top: 0.15rem;
            padding-bottom: 0.15rem;
        }
        .sidebar-divider {
            border-top: 1px solid #e6ecf5;
            margin: 0.75rem 0 1rem 0;
        }
        .saved-row {
            border-radius: 8px;
            padding: 0.35rem 0.35rem;
            margin-bottom: 0.35rem;
            border: 1px solid #dfe6f2;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.06);
        }
        .saved-row .stCaption {
            font-size: 0.75rem;
            line-height: 1.1;
            color: #0b0f1a;
        }
        .saved-row.even {
            background: #ffffff;
        }
        .saved-row.odd {
            background: #10121a;
        }
        .saved-row button {
            padding: 0.2rem 0.35rem !important;
            font-size: 0.75rem !important;
            white-space: nowrap !important;
            min-width: 64px !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.title("PDF / Image to Markdown - Local GLM-OCR")
    st.caption("Offline-only: the app calls only your local Ollama instance.")

    with st.sidebar:
        st.header("Settings")
        mode = st.radio(
            "Conversion mode",
            ["Multimodal model (deep)", "Text extraction (fast)"],
            help=(
                "Multimodal model: sends each page image to Ollama (handles scans, "
                "figures, tables) — one file at a time.\n\n"
                "Text extraction: pulls the existing text layer with PyMuPDF, no model. "
                "Fast and supports batching several PDFs sequentially. Not for scanned "
                "(image-only) PDFs."
            ),
        )
        text_mode = mode == "Text extraction (fast)"
        if text_mode:
            st.caption("Fast local text extraction · multiple PDFs allowed.")
        ollama_url = st.text_input(
            "Ollama /api/generate URL", value=DEFAULT_OLLAMA_URL, disabled=text_mode
        )
        model = st.text_input("Model", value=DEFAULT_MODEL, disabled=text_mode)
        dpi = st.slider(
            "PDF render DPI", min_value=100, max_value=400, value=DEFAULT_DPI, step=50, disabled=text_mode
        )
        st.markdown("**Image chunking** *(images only)*")
        img_chunk_width = st.slider(
            "Chunk width (px)", min_value=500, max_value=4000, value=1500, step=100, disabled=text_mode
        )
        img_chunk_height = st.slider(
            "Chunk height (px)", min_value=500, max_value=4000, value=1500, step=100, disabled=text_mode
        )
        img_overlap = st.slider(
            "Overlap (px)", min_value=0, max_value=500, value=200, step=50, disabled=text_mode
        )
        prompt = st.text_area(
            "Prompt",
            value=(
                "Convert this page to clean Markdown. Preserve tables, figures, and headings. "
                "Use Markdown tables where appropriate. Avoid HTML tables. "
                "Do not wrap the output in code fences."
            ),
            height=140,
            disabled=text_mode,
        )

        st.markdown('<div class="sidebar-divider"></div>', unsafe_allow_html=True)

        st.subheader("Saved Conversions")
        converted = st.session_state.get("converted_files", [])
        if converted:
            is_converting = st.session_state.get("is_converting", False)
            for idx, item in enumerate(converted):
                row_class = "even" if idx % 2 == 0 else "odd"
                st.markdown(f'<div class="saved-row {row_class}">', unsafe_allow_html=True)
                left, mid, right = st.columns([4, 3, 3])
                with left:
                    st.caption(truncate_title(item["name"]))
                with mid:
                    view_doc = st.session_state.get("view_doc")
                    is_open = view_doc and view_doc.get("name") == item["name"]
                    if is_open:
                        close_key = f"close_{item['name']}"
                        if st.button("Close", key=close_key, use_container_width=True, disabled=is_converting):
                            st.session_state["view_doc"] = None
                    else:
                        open_key = f"open_{item['name']}"
                        if st.button("Open", key=open_key, use_container_width=True, disabled=is_converting):
                            st.session_state["view_doc"] = load_doc_bundle(Path(item["doc_path"]))
                with right:
                    delete_key = f"delete_{item['name']}"
                    if st.button("Delete", key=delete_key, use_container_width=True, disabled=is_converting):
                        try:
                            Path(item["doc_path"]).unlink(missing_ok=True)
                            Path(item["path"]).unlink(missing_ok=True)
                        except OSError:
                            pass
                        remaining = [entry for entry in converted if entry["name"] != item["name"]]
                        st.session_state["converted_files"] = remaining
                        view_doc = st.session_state.get("view_doc")
                        if view_doc and view_doc.get("name") == item["name"]:
                            st.session_state["view_doc"] = None
                        st.rerun()
                st.markdown("</div>", unsafe_allow_html=True)
        else:
            st.caption("No files saved yet.")

    IMAGE_TYPES = ["png", "jpg", "jpeg", "webp", "gif"]
    if text_mode:
        # Text extraction has no model bottleneck, so several PDFs can be queued
        # and processed sequentially. Images have no text layer, so PDFs only.
        uploaded_files = st.file_uploader(
            "Upload one or more PDFs",
            type=["pdf"],
            accept_multiple_files=True,
        )
    else:
        # The multimodal model is the bottleneck: restrict to a single file.
        single = st.file_uploader("Upload a PDF or image", type=["pdf"] + IMAGE_TYPES)
        uploaded_files = [single] if single else []

    if not uploaded_files:
        if text_mode:
            st.info("Upload one or more PDFs to start the text extraction.")
        else:
            st.info("Upload a PDF or an image to start the conversion.")
    else:
        st.session_state["last_file_name"] = uploaded_files[-1].name

        if st.button("Convert"):
            st.session_state["is_converting"] = True
            try:
                st.session_state["last_docs"] = []
                st.session_state["auto_download"] = False
                converted_docs: List[dict] = []

                for uploaded in uploaded_files:
                    file_bytes = uploaded.read()
                    if len(uploaded_files) > 1:
                        st.header(uploaded.name)

                    markdown_pages: List[str] = []
                    page_images: List[bytes] = []

                    if text_mode:
                        with st.spinner(f"Extracting text from {uploaded.name}..."):
                            try:
                                markdown_pages = pdf_to_text_pages(file_bytes)
                            except Exception as exc:
                                st.error(f"Failed to extract text from {uploaded.name}: {exc}")
                                continue
                        st.success(f"Extracted {len(markdown_pages)} page(s).")
                        for idx, page_md in enumerate(markdown_pages, start=1):
                            st.subheader(f"Page {idx}")
                            st.markdown(page_md or "_(empty page)_", unsafe_allow_html=True)
                    else:
                        is_image = uploaded.name.rsplit(".", 1)[-1].lower() in IMAGE_TYPES
                        if is_image:
                            try:
                                raw_img = Image.open(io.BytesIO(file_bytes)).convert("RGB")
                                pages = split_image_with_overlap(
                                    raw_img, img_chunk_width, img_chunk_height, img_overlap
                                )
                            except Exception as exc:
                                st.error(f"Failed to open image: {exc}")
                                continue
                            st.success(f"Image split into {len(pages)} chunk(s).")
                        else:
                            with st.spinner("Rendering PDF pages..."):
                                try:
                                    pages = pdf_to_images(file_bytes, dpi)
                                except Exception as exc:
                                    st.error(f"Failed to render PDF: {exc}")
                                    continue
                            st.success(f"Rendered {len(pages)} pages.")

                        for idx, page in enumerate(pages, start=1):
                            st.subheader(f"Page {idx}")
                            left, right = st.columns(2)

                            with left:
                                png_bytes = image_to_png_bytes(page)
                                page_images.append(png_bytes)
                                st.image(png_bytes, caption=f"Original page {idx}")

                            with right:
                                placeholder = st.empty()
                                partial = ""
                                try:
                                    image_b64 = image_to_base64(page)
                                    for chunk in stream_ollama_markdown(ollama_url, model, image_b64, prompt):
                                        partial += chunk
                                        placeholder.markdown(partial, unsafe_allow_html=True)
                                except Exception as exc:
                                    placeholder.error(f"Ollama request failed: {exc}")
                                    partial = ""

                                markdown_pages.append(partial)

                    output_name, final_md, doc = persist_doc(uploaded.name, markdown_pages, page_images)
                    if doc:
                        converted_docs.append(doc)

                    st.markdown('<div class="section-divider"></div>', unsafe_allow_html=True)
                    st.subheader("Full Markdown")
                    st.markdown(final_md if final_md else "No output generated.", unsafe_allow_html=True)

                st.session_state["last_docs"] = converted_docs
                if converted_docs:
                    st.session_state["view_doc"] = converted_docs[-1]
                    st.session_state["refresh_saved"] = True

                # Auto-download only when a single document was produced; otherwise
                # the per-document download buttons below avoid a burst of downloads.
                if len(converted_docs) == 1 and not st.session_state.get("auto_download"):
                    only = converted_docs[0]
                    b64 = base64.b64encode(only["full_md"].encode("utf-8")).decode("utf-8")
                    st.components.v1.html(
                        f"""
                        <script>
                        const link = document.createElement('a');
                        link.href = "data:text/markdown;base64,{b64}";
                        link.download = "{only['name']}";
                        document.body.appendChild(link);
                        link.click();
                        document.body.removeChild(link);
                        </script>
                        """,
                        height=0,
                    )
                    st.session_state["auto_download"] = True
            finally:
                st.session_state["is_converting"] = False

    if st.session_state.pop("refresh_saved", False):
        st.rerun()

    last_docs = st.session_state.get("last_docs", [])
    if last_docs:
        st.markdown('<div class="section-divider"></div>', unsafe_allow_html=True)
        st.subheader("Current Conversion")
        for doc in last_docs:
            if len(last_docs) > 1:
                st.header(doc["name"])
            images = doc.get("images") or []
            for idx, page_md in enumerate(doc.get("pages", []), start=1):
                st.subheader(f"Page {idx}")
                if idx <= len(images):
                    left, right = st.columns(2)
                    with left:
                        st.image(images[idx - 1], caption=f"Original page {idx}")
                    with right:
                        st.markdown(page_md, unsafe_allow_html=True)
                else:
                    st.markdown(page_md or "_(empty page)_", unsafe_allow_html=True)
            st.markdown('<div class="section-divider"></div>', unsafe_allow_html=True)
            st.subheader("Full Markdown")
            st.markdown(doc.get("full_md") or "No output generated.", unsafe_allow_html=True)
            st.download_button(
                "Download Markdown",
                data=doc.get("full_md", ""),
                file_name=doc["name"],
                mime="text/markdown",
                key=f"dl_{doc['name']}",
            )

    current_doc = st.session_state.get("view_doc")
    if current_doc:
        st.markdown('<div class="section-divider"></div>', unsafe_allow_html=True)
        st.subheader(f"Saved: {current_doc.get('name', '')}")
        for idx, page_md in enumerate(current_doc.get("pages", []), start=1):
            st.subheader(f"Page {idx}")
            st.markdown(page_md, unsafe_allow_html=True)
        st.markdown('<div class="section-divider"></div>', unsafe_allow_html=True)
        st.subheader("Full Markdown")
        st.markdown(current_doc.get("full_md") or "No output generated.", unsafe_allow_html=True)


if __name__ == "__main__":
    main()
