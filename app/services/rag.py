"""Retrieval for the clinical assistant (the "R" in RAG).

Plain-language summary:
1. Read every document in the knowledge folder and cut it into small passages.
2. Turn each passage into numbers with TF-IDF (a classic word-importance method).
3. For a question, find the passages whose words match best.
4. Only those passages are shown to the LLM, and it may answer only from them.

No GPU, no downloads, no vector database: it runs anywhere scikit-learn runs.
"""
import re
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from app.config import KNOWLEDGE_DIR

CHUNK_CHARS = 900     # size of one passage
OVERLAP_CHARS = 150   # passages overlap a little so a sentence is not cut in half
TOP_K = 4             # how many passages the LLM gets to see
SKIP_FILES = {"readme.md"}


@dataclass
class Chunk:
    document: str
    page: int | None
    text: str


# ------------------------------------------------------------ privacy helper
_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s\-]{6,}\d)(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def redact(text: str) -> str:
    """Removes phone numbers and e-mail addresses before text goes anywhere.
    It cannot find names, so the screen also tells staff not to type them."""
    text = _EMAIL.sub("[email removed]", text)
    return _PHONE.sub("[number removed]", text)


# ----------------------------------------------------------- reading files
def _read_documents(folder: Path):
    """Yields (document name, page number or None, text)."""
    for path in sorted(folder.glob("*")):
        if path.name.lower() in SKIP_FILES:
            continue
        suffix = path.suffix.lower()
        if suffix in (".txt", ".md"):
            yield path.name, None, path.read_text(encoding="utf-8", errors="ignore")
        elif suffix == ".pdf":
            from pypdf import PdfReader  # imported here so text-only setups still work

            try:
                reader = PdfReader(str(path))
                for number, page in enumerate(reader.pages, start=1):
                    yield path.name, number, page.extract_text() or ""
            except Exception:
                continue  # an unreadable PDF should not stop the whole assistant


def _split(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    step = CHUNK_CHARS - OVERLAP_CHARS
    pieces = (text[i : i + CHUNK_CHARS] for i in range(0, len(text), step))
    return [p for p in pieces if len(p.strip()) > 80]


# ------------------------------------------------------------------- index
class Index:
    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform([c.text for c in chunks])

    def search(self, query: str, k: int = TOP_K) -> list[tuple[Chunk, float]]:
        scores = linear_kernel(self.vectorizer.transform([query]), self.matrix).ravel()
        best = scores.argsort()[::-1][:k]
        return [(self.chunks[i], float(scores[i])) for i in best if scores[i] > 0]


_index: Index | None = None
_loaded = False
_lock = Lock()


def build_index(folder: str | Path | None = None) -> Index | None:
    folder = Path(folder or KNOWLEDGE_DIR)
    if not folder.is_dir():
        return None
    chunks = []
    for doc, page, text in _read_documents(folder):
        # Markdown files: keep each "## section" together. Other files: fixed-size passages.
        sections = re.split(r"(?m)^(?=## )", text) if doc.lower().endswith(".md") else [text]
        for section in sections:
            for piece in _split(section):
                chunks.append(Chunk(doc, page, piece))
    return Index(chunks) if chunks else None


def get_index() -> Index | None:
    """Built once, the first time it is needed. Restart the server after adding documents."""
    global _index, _loaded
    with _lock:
        if not _loaded:
            _index = build_index()
            _loaded = True
        return _index


def document_summary() -> list[dict]:
    index = get_index()
    if index is None:
        return []
    counts: dict[str, int] = {}
    for c in index.chunks:
        counts[c.document] = counts.get(c.document, 0) + 1
    return [{"name": name, "passages": n} for name, n in sorted(counts.items())]


# ------------------------------------------------------------------ prompt
def build_prompt(question: str, case_text: str, hits: list[tuple[Chunk, float]]) -> str:
    excerpts = []
    for n, (chunk, _score) in enumerate(hits, start=1):
        where = f"{chunk.document}, page {chunk.page}" if chunk.page else chunk.document
        excerpts.append(f"[{n}] ({where}) {chunk.text}")
    return (
        "You are a decision-support assistant for nurses and doctors in a government hospital in India.\n"
        "Rules:\n"
        "- Use ONLY the numbered excerpts below. If they do not answer the question, reply exactly: "
        '"The loaded documents do not answer this."\n'
        "- Do not diagnose and do not give drug doses.\n"
        "- Say what the guideline says and cite the excerpt number, like [1].\n"
        "- Keep it under 150 words, in plain English.\n"
        "- The nurse or doctor makes every decision.\n\n"
        f"Case (no name or contact details): {case_text or 'none given'}\n"
        f"Question: {question}\n\n"
        "Excerpts:\n" + "\n\n".join(excerpts) + "\n\nAnswer:"
    )
