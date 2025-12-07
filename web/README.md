# Reader — AI-native PDF reader (starter)

Reader is a minimal Django web application that provides an AI-enhanced PDF book reader. The web UI includes a book list and a reader view where a chat sidebar can be scoped to the current page (useful for retrieval-augmented workflows).

**Features**
- Book listing and PDF reader (uses `pdf.js` for page rendering).
- Chat sidebar designed to integrate with an embeddings/LLM backend.
- Upload and serve PDFs from `media/` (configurable via `MEDIA_ROOT`).

**Demo video**

A short demo is included at `docs/demo.mp4`. You can open it locally or view it in a markdown viewer that supports video embedding. Example HTML embed (for local preview):

```html
<video controls src="docs/demo.mp4" style="max-width:100%;"></video>
```

**Quick start (Windows PowerShell)**

```powershell
cd C:\Users\raksh\Documents\Projects\Reader\web
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/books/` to view the app.

**Notes**
- Uploaded PDFs are stored in `MEDIA_ROOT` (default: `media/`).
- The reader uses `pdf.js` to render pages and track the current page for chat context.
- To enable AI chat features, configure your embeddings/LLM backend and set any required API keys.
# Reader — AI-native PDF reader (starter)

This is a minimal Django web app that implements a PDF book reader with a chat sidebar scoped to the current page.

Quick setup (Windows PowerShell):

```powershell
cd c:\Users\raksh\Documents\Projects\Reader\web
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/books/` to view the app.

Notes:
- Uploaded PDFs are stored in `MEDIA_ROOT` (default: `media/`).
- The reader uses `pdf.js` to render pages and track the current page for chat context.
- This is a starter app — you can wire an AI backend to the chat endpoints later.
