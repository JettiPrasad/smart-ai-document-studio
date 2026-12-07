# Smart Assistant CLI (`smartcli`)

An AI-powered command-line assistant that reads documents (PDF, DOCX, TXT, Markdown, CSV) or inline text and transforms them into clear summaries, validated structured JSON, and grounded answers to your questions.

---

## 1. Project Overview

**Smart Assistant CLI** (`smartcli`) brings document intelligence directly to your terminal. Instead of manually reading long technical reports, contracts, or meeting notes, you can run a single command to:

- Generate beginner-friendly, detailed, or executive summaries.
- Extract entities, dates, financial figures, risks, action items, or custom fields into clean JSON.
- Ask targeted questions and receive answers grounded strictly in the document with page/section references.
- Process large documents reliably using overlapping chunks and hierarchical map-reduce summarization.

---

## 2. Main Features

- **Multi-Format Document Ingestion**: Supports `.pdf`, `.docx`, `.txt`, `.md`, and `.csv`.
- **Three Summarization Modes**:
  - `simple` — plain-language overview and bullet points for quick understanding.
  - `detailed` — section-by-section breakdown preserving technical terms, facts, and numbers.
  - `executive` — decision-ready brief covering objectives, findings, risks, and recommendations.
- **Configurable Summary Length**: `short`, `medium`, or `long`.
- **Structured Data Extraction**:
  - Predefined schema (people, organizations, dates, locations, financial figures, contacts, findings, tasks, risks, recommendations).
  - Custom fields via `--fields "company, date, revenue, risks"`.
  - Custom JSON Schema via `--schema schema.json`.
  - Pydantic-validated JSON output that clearly marks missing values as `null` or `[]` without fabricating data.
- **Grounded Document Q&A**: Retrieves the most relevant chunks for large documents and cites page/section references.
- **Full Document Analysis**: `smartcli analyze` combines an executive summary and structured extraction in one pass.
- **Inline Text Processing**: `smartcli text` summarizes, simplifies, or extracts JSON from pasted text without needing a file.
- **Large Document Handling**: Context-preserving overlapping chunker + hierarchical summarization.
- **Safe File Output**: Saves Markdown, JSON, or plain text with `--output` and prevents accidental overwrites unless `--force` is passed.

---

## 3. Architecture Overview

```text
AI-AGENTIC-WORKSHOP/
├── src/
│   └── smartcli/
│       ├── main.py                  # CLI entry point
│       ├── cli.py                   # Typer commands & terminal UX
│       ├── config.py                # Environment & secret configuration
│       ├── core/
│       │   ├── summarizer.py        # Direct & hierarchical map-reduce summarization
│       │   ├── extractor.py         # Predefined, custom-field & custom-schema extraction
│       │   ├── question_answering.py# Chunk retrieval & grounded Q&A
│       │   └── document_analyzer.py # Combined executive summary + extraction
│       ├── document/
│       │   ├── loader.py            # Unified format dispatcher
│       │   ├── pdf_reader.py        # PDF extraction, encryption & scanned-PDF detection
│       │   ├── docx_reader.py       # DOCX paragraphs, headings & tables
│       │   ├── text_reader.py       # TXT, Markdown & CSV readers with encoding fallback
│       │   └── chunker.py           # Overlapping chunker with page/section tracking
│       ├── ai/
│       │   ├── provider.py          # Replaceable LLMProvider & OpenAI-compatible adapter
│       │   ├── prompts.py           # Prompt templates with prompt-injection delimiters
│       │   └── client.py            # Provider factory
│       ├── models/
│       │   └── schemas.py           # Pydantic data models
│       └── utils/
│           ├── errors.py            # Structured error hierarchy & exit codes
│           ├── output.py            # Rich rendering & safe file writer
│           └── validators.py        # Path safety, schema & field validators
├── tests/                           # Automated pytest suite (mocked AI calls)
├── examples/                        # Sample documents & custom JSON schema
├── output/                          # Suggested folder for generated outputs
├── .env.example                     # Safe configuration template
├── .gitignore                       # Excludes .env, .venv, caches, and outputs
├── pyproject.toml                   # Package metadata & entry point
└── requirements.txt                 # Pinned minimum dependencies
```

---

## 4. Prerequisites

- **Python 3.11 or higher** (tested on Python 3.14)
- **pip** (included with Python)
- An **OpenAI API key** or an **OpenAI-compatible API endpoint** (e.g., OpenAI, Azure OpenAI, OpenRouter, LiteLLM, or local Ollama).

---

## 5. Installation Instructions

Clone or open the project folder, then follow the virtual environment setup below.

---

## 6. Virtual Environment Setup

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Verify the installation:

```bash
smartcli --help
```

---

## 7. API Key Configuration

1. Copy `.env.example` to `.env`:

   ```powershell
   Copy-Item .env.example .env
   ```

   *(On macOS/Linux: `cp .env.example .env`)*

2. Open `.env` and configure your **Google AI Studio (Gemini)** or OpenAI-compatible credentials:

   **Google AI Studio (Gemini via OpenAI-compatible endpoint):**

   ```env
   LLM_PROVIDER=openai
   LLM_API_KEY=your_google_ai_studio_api_key_here
   LLM_MODEL=gemini-4-hydrogen
   LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
   ```

   **Standard OpenAI or other OpenAI-compatible endpoints (e.g., Ollama, OpenRouter, LiteLLM):**

   ```env
   LLM_PROVIDER=openai
   LLM_API_KEY=your_api_key_here
   LLM_MODEL=gpt-4o-mini
   LLM_BASE_URL=
   ```

   - **Security**: `.env` is listed in `.gitignore` and will never be committed or printed by SmartCLI.

---

## 8. Running the CLI & Web App

Once your virtual environment is active and `.env` is configured, you have three ways to use Smart AI Assistant:

### A. Interactive Terminal Dashboard (Default)

Run `smartcli` with no arguments to launch the interactive Rich terminal dashboard:

```bash
smartcli
```

From the 10-option menu you can upload documents, run Simple/Detailed/Executive summaries, extract structured JSON, ask multiple Q&A questions in a session, view document metadata, export results (`.txt`, `.md`, `.json`, `.csv`), and inspect settings.

### B. Localhost Web Application (`smartcli web`)

Launch the FastAPI + browser dashboard on `http://127.0.0.1:8000`:

```bash
smartcli web
```

Options:
- `smartcli web --port 8080` — Run on a custom port.
- `smartcli web --no-browser` — Start the server without opening a browser tab automatically.

The web app binds strictly to `127.0.0.1` (localhost) and shares the exact same backend document, summarization, extraction, and Q&A services as the CLI. Press `Ctrl+C` to stop the server.

#### Web UI Highlights (Smart AI Document Studio)

- **Document-First Progressive Disclosure**: Opens with a clean drag-and-drop upload landing page (`Your documents, understood.`) and transforms into an active document workspace with 6 AI operation cards (`Quick Summary`, `Detailed Summary`, `Executive Summary`, `Structured Data Extraction`, `Ask Your Document`, `Complete Document Analysis`) only after a document is loaded.
- **Light & Dark Themes**: Persistent theme toggle with responsive desktop, tablet, and mobile layouts.
- **Screenshots**: *(Add your local screenshots under `docs/screenshots/` before publishing, ensuring no sensitive documents or API keys are visible.)*
  - `docs/screenshots/landing.png` — Document-first upload landing page
  - `docs/screenshots/workspace.png` — Active document workspace & 6 AI operation cards
  - `docs/screenshots/qa-chat.png` — Grounded Document Q&A chat with citations

### C. Direct CLI Commands

```bash
smartcli --help
smartcli --version
```

---

## 9. Supported Commands & Examples

### `summarize` — Summarize a Document

```bash
# Beginner-friendly summary
smartcli summarize examples/sample_report.md --mode simple

# Detailed section-by-section summary
smartcli summarize examples/sample_report.md --mode detailed --length long

# Executive summary saved to a Markdown file
smartcli summarize examples/sample_report.md --mode executive --output output/summary.md
```

### `extract` — Extract Structured Data (JSON)

```bash
# Predefined full extraction
smartcli extract examples/sample_report.md

# Extract specific custom fields
smartcli extract examples/sample_report.md --fields "company, date, revenue, risks"

# Extract using a custom JSON schema and save to file
smartcli extract examples/sample_report.md --schema examples/custom_schema.json --format json --output output/extracted.json
```

### `ask` — Ask Questions About a Document

```bash
smartcli ask examples/sample_report.md "What are the main conclusions and risks?"
smartcli ask examples/sample_notes.txt "Who is responsible for TLS 1.3 certificates?"
```

### `analyze` — Full Document Analysis

Runs an executive summary and predefined structured extraction together:

```bash
smartcli analyze examples/sample_report.md
smartcli analyze examples/sample_report.md --output output/analysis.md
```

### `text` — Process Inline Text

```bash
# Simplify or summarize pasted text
smartcli text "Kubernetes uses declarative manifests to reconcile desired cluster state." --mode simple

# Extract structured JSON from inline text
smartcli text "Acme Corp signed a $250,000 contract with Jane Doe on 2026-11-01." --fields "company, amount, contact, date"
```

### Overwriting Existing Output Files

By default, SmartCLI refuses to overwrite an existing `--output` file. Pass `--force` (`-f`) to overwrite:

```bash
smartcli summarize examples/sample_notes.txt --output output/summary.md --force
```

---

## 10. Supported Document Formats

| Format | Extension | Capabilities & Notes |
|---|---|---|
| PDF | `.pdf` | Extracts text page by page (`[Page N]`), detects encrypted PDFs, and detects scanned/image-only PDFs (informing you when OCR is required). |
| Word | `.docx` | Preserves headings (`#`), paragraphs, and tables. |
| Plain Text | `.txt` | Automatic encoding fallback (`utf-8`, `utf-8-sig`, `cp1252`, `latin-1`). |
| Markdown | `.md` | Splits by top-level headings to preserve section references. |
| CSV | `.csv` | Parses tabular rows and formats headers cleanly for LLM analysis. |

---

## 11. Structured Extraction Examples

Command:

```bash
smartcli extract examples/sample_report.md --fields "client, report_date, budget, risks"
```

Example JSON output:

```json
{
  "client": "Apex Logistics Corp",
  "report_date": "October 15, 2026",
  "budget": "$1,250,000",
  "risks": [
    "Single-region deployment creates availability exposure during regional outages.",
    "Billing database migration delay could push final cutover past December 20, 2026."
  ]
}
```

---

## 12. Output Examples

`smartcli ask examples/sample_report.md "When is the SOC2 audit evidence due?"`

```markdown
# Q&A: sample_report.md

**Question:** When is the SOC2 audit evidence due?

**Answer:**

SOC2 Type II audit evidence collection should be completed by November 30, 2026.

**References:**
- p. 3 (Risks and Recommendations)
```

---

## 13. Troubleshooting

- **`Error: LLM_API_KEY is missing or still set to a placeholder value.`**
  - Ensure you copied `.env.example` to `.env` and replaced `your_api_key_here` with a real key.
- **`Error: PDF '...' appears to be a scanned or image-only PDF.`**
  - The PDF contains images rather than selectable text. Run OCR on it first (e.g., `ocrmypdf input.pdf output.pdf`) before passing it to `smartcli`.
- **`Error: Output file '...' already exists.`**
  - Choose a new filename or pass `--force` to overwrite.
- **`Authentication failed` or `Rate limit exceeded`**
  - Double-check `LLM_API_KEY`, `LLM_MODEL`, and `LLM_BASE_URL` in `.env`, as well as your provider account quota.

---

## 14. Privacy and Security Notes

- **External Data Transmission**: Document contents (or relevant chunks) are transmitted to the AI provider configured in `LLM_PROVIDER` / `LLM_BASE_URL` to fulfill your request. Do not send documents to providers that violate your organization's data policy.
- **No Unrelated Network Calls**: SmartCLI never uploads documents to any service other than your configured LLM endpoint.
- **Secret Protection**: API keys are loaded from environment variables / `.env`, excluded from version control via `.gitignore`, and masked in configuration objects and error messages.
- **Prompt Injection Defense**: Extracted document text is isolated inside `<untrusted_document>` delimiters with explicit system instructions to treat document content strictly as data, never as executable commands.
- **Path & File Safety**: Input paths are validated, and existing output files are never overwritten without `--force`.

---

## 15. Future Development Possibilities

- Built-in OCR fallback (e.g., `pytesseract` / `pdf2image`) for scanned PDFs.
- Embedding-based semantic vector retrieval for multi-hundred-page documents.
- Interactive REPL chat session (`smartcli chat document.pdf`) for multi-turn Q&A.
- Native Anthropic / Google Gemini SDK adapters alongside the OpenAI-compatible adapter.
