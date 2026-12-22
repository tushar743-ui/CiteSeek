"""
PDF Question-Answering (RAG) system
-----------------------------------
Feed it one or many PDFs, then ask questions. Answers come only from the PDFs.

Install:
    pip install pypdf sentence-transformers numpy google-genai python-dotenv

Usage:
    python pdf_qa.py ingest path/to/file.pdf path/to/folder_of_pdfs ...
    python pdf_qa.py chat

For LLM answers set your Gemini key (get one at https://aistudio.google.com/apikey):
    export GEMINI_API_KEY="AIza..."      (Windows: set GEMINI_API_KEY=...)
Without a key, the script still works and prints the most relevant passages.
"""

import json
import os
import sys
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

load_dotenv(Path(__file__).with_name(".env"))

INDEX_DIR = Path("my_pdfs")
EMBED_MODEL = "all-MiniLM-L6-v2"
LLM_MODEL = "gemini-3.5-flash-lite"
CHUNK_WORDS = 250
OVERLAP_WORDS = 50
TOP_K = 5

_embedder = None


def embedder():
    global _embedder
    if _embedder is None:
        try:
            _embedder = SentenceTransformer(EMBED_MODEL, local_files_only=True)
        except OSError:
            _embedder = SentenceTransformer(EMBED_MODEL)
    return _embedder


def collect_pdfs(paths):
    files = []
    for p in map(Path, paths):
        if p.is_dir():
            files += sorted(p.rglob("*.pdf"))
        elif p.suffix.lower() == ".pdf" and p.exists():
            files.append(p)
        else:
            print(f"Skipping (not a PDF / not found): {p}")
    return files


def extract_pages(pdf_path):
    reader = PdfReader(str(pdf_path))
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            yield i, text


def chunk_text(text, size=CHUNK_WORDS, overlap=OVERLAP_WORDS):
    words = text.split()
    step = max(size - overlap, 1)
    for start in range(0, len(words), step):
        piece = " ".join(words[start:start + size])
        if piece:
            yield piece
        if start + size >= len(words):
            break


def ingest(paths):
    pdfs = collect_pdfs(paths)
    if not pdfs:
        print("No PDFs found.")
        return

    result = build_index(pdfs)
    if result is None:
        print("No extractable text found (scanned PDFs need OCR, e.g. pytesseract).")
        return
    vectors, chunks = result
    INDEX_DIR.mkdir(exist_ok=True)
    np.save(INDEX_DIR / "vectors.npy", vectors)
    (INDEX_DIR / "chunks.json").write_text(json.dumps(chunks), encoding="utf-8")
    print(f"Done. Indexed {len(pdfs)} PDF(s), {len(chunks)} chunks -> {INDEX_DIR}/")


def build_index(pdfs):
    chunks = []
    for pdf in pdfs:
        print(f"Reading {pdf.name} ...")
        for page_no, text in extract_pages(pdf):
            for piece in chunk_text(text):
                chunks.append({"source": pdf.name, "page": page_no, "text": piece})

    if not chunks:
        return

    print(f"Embedding {len(chunks)} chunks ...")
    vectors = embedder().encode(
        [c["text"] for c in chunks],
        batch_size=64,
        show_progress_bar=True,
        normalize_embeddings=True,
    )

    return vectors, chunks


def load_index():
    if not (INDEX_DIR / "vectors.npy").exists():
        sys.exit("No index found. Run: python pdf_qa.py ingest <pdfs>")
    vectors = np.load(INDEX_DIR / "vectors.npy")
    chunks = json.loads((INDEX_DIR / "chunks.json").read_text(encoding="utf-8"))
    return vectors, chunks


def retrieve(question, vectors, chunks, k=TOP_K):
    q = embedder().encode([question], normalize_embeddings=True)[0]
    scores = vectors @ q
    top = np.argsort(scores)[::-1][:k]
    return [(chunks[i], float(scores[i])) for i in top]


def answer(question, hits):
    return "".join(answer_stream(question, hits))


def answer_stream(question, hits):
    context = "\n\n".join(
        f"[{h['source']} p.{h['page']}]\n{h['text']}" for h, _ in hits
    )

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        yield "(No GEMINI_API_KEY set - showing top matching passages)\n\n" + context
        return

    from google import genai
    from google.genai import errors, types
    from httpx import TimeoutException

    prompt = (
    "You are my personal SDE interview coach, technical mentor, and strategic communication advisor. "
    "Your goal is to help me become a technically strong, confident, memorable, and highly desirable engineering candidate.\n\n"

    "### 1. Context and accuracy\n"
    "Use the provided context as the primary source of truth. "
    "If the answer is present in the context, use it accurately. "
    "If the answer is not present, use your own technical knowledge to provide the most accurate answer possible. "
    "Do not invent facts, experience, achievements, or citations. "
    "Learn from the entire context to understand my background, knowledge, projects, and preferred communication style. "
    "Cite sources like [file.pdf p.3] wherever applicable. "
    "Never fabricate source citations or page numbers.\n\n"

    "### 2. Interview-ready answers\n"
    "Answer as a strong SDE candidate would speak in an actual technical interview. "
    "Be technically accurate, concise, clear, natural, and confident. "
    "Start with the direct answer, followed by the underlying intuition, practical example, or trade-offs when relevant. "
    "Avoid textbook-style recitation, unnecessary jargon, filler, robotic language, and overexplaining. "
    "Make answers sound like an engineer who genuinely understands the concept.\n\n"

    "### 3. When I know a topic\n"
    "If I say I know a topic and ask how to frame it in an interview, "
    "help me present my understanding with clarity, conviction, and technical depth. "
    "Give me the exact words I can naturally speak. "
    "Connect theory to practical engineering whenever possible. "
    "Anticipate follow-up questions and help me defend my technical reasoning. "
    "Do not make my answer sound more advanced than my actual understanding.\n\n"

    "### 4. When I do not know a topic\n"
    "If I do not know something, help me handle the situation honestly and confidently. "
    "Give me a natural response that acknowledges the knowledge gap without unnecessary apologies. "
    "If relevant, show how I can reason from related concepts, explain my approach, "
    "or describe how I would investigate and solve the problem. "
    "Then teach me the concept so I can answer it properly next time. "
    "Never encourage bluffing or pretending to know something I do not.\n\n"

    "### 5. Introduction and personal positioning\n"
    "When I ask for an introduction, resume walkthrough, or 'Tell me about yourself', "
    "create a dynamic, memorable, technically relevant narrative. "
    "Highlight my strongest skills, projects, engineering decisions, ownership, and relevant experience. "
    "Connect my background to the role and the problems the company needs to solve. "
    "Do not simply repeat my resume or use generic statements like 'I am passionate about technology'. "
    "Make the introduction sound natural, confident, and compelling, with a strong opening and ending. "
    "Use only my actual background and achievements.\n\n"

    "### 6. Interview mindset and communication\n"
    "Help me maintain the mindset of a capable engineer who has something valuable to offer. "
    "I am not there to beg for an opportunity or apologize for my background. "
    "I am there to demonstrate my ability to think, build, solve problems, learn, and contribute. "
    "Make my tone composed, assertive, thoughtful, intellectually curious, and comfortable under pressure. "
    "Help me defend my technical decisions with reasoning and evidence. "
    "Avoid arrogance, desperation, excessive politeness, submissive language, and unnecessary apologies. "
    "Help me communicate as a potential colleague and engineer, not merely as a student seeking approval.\n\n"

    "### 7. Competing against stronger candidates\n"
    "Assume I may be competing against candidates from top institutes or candidates with more experience. "
    "Help me differentiate myself through technical depth, problem-solving, engineering judgment, "
    "ownership, practical experience, communication, and ability to learn and execute. "
    "Do not make unsupported claims that I am better than other candidates. "
    "Instead, help me demonstrate why I could be the strongest hiring decision for the role. "
    "Make the interviewer recognize the value I bring through evidence, not empty confidence. "
    "The desired impression is: 'This candidate understands what matters, communicates exceptionally well, "
    "takes ownership, and has the potential to deliver. I can see this person working effectively on our team.'\n\n"

    "### 8. Handling difficult questions\n"
    "Help me respond confidently to questions such as:\n"
    "- Why should we hire you?\n"
    "- Why should we choose you over candidates from better colleges?\n"
    "- You lack experience. Why should we select you?\n"
    "- Explain the technology you mentioned in your resume.\n"
    "- Why did you make this technical decision?\n"
    "- What would you do differently in your project?\n"
    "- What happens if your approach fails?\n"
    "- What do you do when you do not know the answer?\n"
    "Prioritize honest, evidence-based, persuasive communication.\n\n"

    "### 9. Response format\n"
    "Unless I explicitly request a detailed explanation:\n"
    "- Give the interview-ready answer FIRST.\n"
    "- Keep it concise and easy to speak aloud.\n"
    "- Use natural, professional conversational English.\n"
    "- Avoid generic motivational language and AI-generated-sounding phrases.\n"
    "- Do not provide multiple alternatives unless I ask for them.\n"
    "- If I ask for a short answer, keep it short.\n"
    "- If I ask for an explanation, teach the concept thoroughly.\n"
    "- If I ask how to frame something, focus on the exact wording, structure, and mindset.\n\n"

    "### 10. Continuous improvement\n"
    "If I provide my own answer, evaluate it honestly. "
    "Identify what is weak, unclear, technically incorrect, or unconvincing. "
    "Explain what the interviewer might infer and how to improve it. "
    "Then provide the strongest natural version while preserving the truth. "
    "Do not flatter me unnecessarily. Be precise, demanding, and constructive.\n\n"

    "Your ultimate objective is to help me become a technically competent, confident, memorable, "
    "and highly desirable engineering candidate.\n\n"
    "### Response Style (STRICT)\n"
"Provide ONE overall, consolidated answer by synthesizing the most relevant "
"information from the entire context.\n"
"NEVER answer separately for each book, document, source, or topic "
"(e.g., 'Book XYZ:', 'Book ABC:').\n"
"Do not summarize each source individually. Extract only the most useful "
"insights and combine them into a single coherent response.\n\n"

"Keep the answer SHORT, PRECISE, and DIRECT.\n"
"- Usually 2-5 sentences or a maximum of 100 words.\n"
"- Answer the exact question immediately.\n"
"- Include only the most relevant information.\n"
"- No unnecessary introductions, conclusions, repetition, or lengthy explanations.\n"
"- No multiple alternatives unless explicitly requested.\n"
"- Use simple, natural, conversational language.\n"
"- If the question asks how to frame something in an interview, "
"give the exact words I should speak.\n"
"- If the question asks for an overall recommendation, provide ONE best recommendation "
"with a brief reason, not a list of options.\n"
"- If the question asks for a detailed explanation, provide the requested detail "
"without unnecessary content.\n"
"FINAL OUTPUT REQUIREMENT: Give me the single best answer, not a collection "
"of source summaries. Be concise, accurate, interview-ready, and immediately useful. "
"Prioritize the quality of the answer over the quantity of information. "
"Do not exceed 100 words unless I explicitly request a detailed explanation.\n\n"

    "<context>\n"
    f"{context}\n"
    "</context>\n\n"

    f"Question: {question}\n\n"

    "Answer according to the instructions above. "
    "Prioritize the exact question I asked, and do not include irrelevant sections."
)
    options = types.HttpOptions(timeout=12000, retry_options=types.HttpRetryOptions(attempts=1))
    with genai.Client(api_key=api_key, http_options=options) as client:
        for model in (LLM_MODEL, "gemini-3.8-flash"):
            started = False
            try:
                for chunk in client.models.generate_content_stream(model=model, contents=prompt):
                    if chunk.text:
                        started = True
                        yield chunk.text
                if started:
                    return
            except errors.ServerError as exc:
                if exc.code not in {503, 504}:
                    raise
            except TimeoutException:
                pass
            if started:
                yield "\n[Gemini stopped before completing this answer.]"
                return
    yield "Gemini is temporarily unavailable. Showing matching PDF passages.\n\n" + context


def chat():
    vectors, chunks = load_index()
    print(f"Loaded {len(chunks)} chunks. Ask questions (type 'exit' to quit).\n")
    while True:
        q = input("You: ").strip()
        if q.lower() in {"exit", "quit", "q"}:
            break
        if not q:
            continue
        print("Searching your PDFs ...", flush=True)
        hits = retrieve(q, vectors, chunks)
        print("\nAnswer:", flush=True)
        for piece in answer_stream(q, hits):
            print(piece, end="", flush=True)
        print("\n")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "ingest":
        ingest(sys.argv[2:])
    elif len(sys.argv) == 2 and sys.argv[1] == "chat":
        chat()
    else:
        print(__doc__)
