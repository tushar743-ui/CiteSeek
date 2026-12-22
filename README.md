# CiteSeek - Local PDF Q&A

CiteSeek is a command-line retrieval-augmented generation (RAG) application for asking questions across one or more PDF documents. It extracts PDF text, creates a local semantic index with sentence embeddings, retrieves the most relevant passages, and optionally uses Google Gemini to produce a concise interview-ready answer.

## Features

- Index a PDF file or every PDF in a directory
- Split document text into overlapping chunks
- Create embeddings locally with `all-MiniLM-L6-v2`
- Retrieve the top matching passages using cosine similarity
- Work without an API key by displaying the matched passages
- Use Gemini for synthesized answers when `GEMINI_API_KEY` or `GOOGLE_API_KEY` is configured
- Cite the source filename and page number with generated answers

## Project Structure

```text
pdf_qa.py           # PDF ingestion, indexing, retrieval, and chat application
my_pdfs/            # Source PDFs and generated index files
my_pdfs/chunks.json # Text chunks with source names and page numbers
my_pdfs/vectors.npy # Cached embedding vectors
.env                # Local API key configuration (ignored by Git)
.venv/              # Optional local Python virtual environment
```

## Requirements

- Python 3.10 or newer
- An optional Google Gemini API key for LLM-generated answers

## Installation

From the project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install pypdf sentence-transformers numpy google-genai python-dotenv
```

If PowerShell prevents virtual environment activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## API Key Configuration

For passage-only answers, no API key is required.

To enable Gemini-generated answers, create a `.env` file in the project root:

```dotenv
GEMINI_API_KEY=your_api_key_here
```

Alternatively, set an environment variable in PowerShell:

```powershell
$env:GEMINI_API_KEY="your_api_key_here"
```

The `.env` file is excluded by `.gitignore`. Never commit or share your API key.

## Usage

### Ingest PDFs

Index one or more PDF files:

```powershell
python pdf_qa.py ingest "C:\path\to\document.pdf"
```

Index every PDF in a folder, including nested folders:

```powershell
python pdf_qa.py ingest ".\my_pdfs"
```

You can provide multiple inputs:

```powershell
python pdf_qa.py ingest "C:\path\to\document.pdf" ".\another-folder"
```

Ingestion writes `my_pdfs/chunks.json` and `my_pdfs/vectors.npy`.

### Start the Chat Interface

```powershell
python pdf_qa.py chat
```

Example:

```text
You: What are the main principles of effective negotiation?
Answer:
...
```

Type `exit`, `quit`, or `q` to stop.

## How It Works

1. **Collection:** PDF paths are resolved individually or recursively for directory inputs.
2. **Extraction:** Text is read page by page with `pypdf`.
3. **Chunking:** Page text is divided into chunks of 250 words with 50-word overlap.
4. **Embedding:** Each chunk is converted to a local vector with `all-MiniLM-L6-v2`.
5. **Retrieval:** The question embedding is compared with every chunk using dot-product cosine similarity.
6. **Answering:** The five closest chunks are sent to Gemini with the question. If no key is configured, CiteSeek prints these passages directly.

## Configuration

The main settings are constants at the top of `pdf_qa.py`:

| Setting | Default | Purpose |
|---|---:|---|
| `INDEX_DIR` | `my_pdfs` | Generated index location |
| `EMBED_MODEL` | `all-MiniLM-L6-v2` | Local sentence embedding model |
| `LLM_MODEL` | `gemini-3.5-flash-lite` | Primary Gemini model used for answers |
| `CHUNK_WORDS` | `250` | Words per text chunk |
| `OVERLAP_WORDS` | `50` | Overlap between consecutive chunks |
| `TOP_K` | `5` | Number of chunks supplied to the answer step |

## Limitations

- Scanned or image-only PDFs require OCR before they can be ingested.
- Answers depend on the quality and extractability of the PDF text.
- Gemini answers should be checked against the cited passages.
- Re-running ingestion rebuilds the complete index from the supplied PDFs.


## Web interface and Vercel

Set the Vercel project root to `web` and use the Vite preset. The build command is `npm run build` and the output directory is `dist`. Add `GEMINI_API_KEY` to the server environment before deploying. Optionally set `GEMINI_MODEL` to a PDF-capable Gemini model available to your key.

The Upload PDF button sends one document (up to 3 MiB) to the Gemini Files API. Questions reuse that file and answers stream back into the page. Refreshing the page clears the selection and answer history. The web app runs on Vercel Node.js Functions independently of the Python CLI and local PDF index.

For local development, put the key in the repository-root `.env`, then run:

```powershell
npm.cmd --prefix web ci
npm.cmd --prefix web run dev
```

Open the local address printed by Vite.
