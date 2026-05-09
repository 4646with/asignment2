import re
import os
from pathlib import Path
from typing import Iterable

import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.documents import Document
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.llms import Ollama
from langchain_community.retrievers import BM25Retriever
from pydantic import BaseModel


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
PREFERRED_PDF_PATHS = [
    Path(r"D:\2026lab\dong\zuoye2\软件与人工智能学院本科生学业预警实施办法.pdf")
]
DEFAULT_OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")

app = FastAPI(title="Academic Warning QA")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

bm25_retriever = None
llm = None
startup_error = None
source_pdf_name = None
indexed_page_count = 0
skipped_page_count = 0
warning_section_lookup = {}
policy_text = ""


class ChatRequest(BaseModel):
    query: str


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def is_noise_page(page_text: str) -> bool:
    text = normalize_text(page_text)
    if not text:
        return True

    appendix_markers = [
        "附件",
        "家长谈话记录表",
        "学业预警通知书",
        "家长回执",
        "存根",
    ]
    if any(marker in text for marker in appendix_markers):
        return True

    return False


def split_main_pages_and_appendix(docs: list[Document]) -> tuple[list[Document], int]:
    main_docs = []
    skipped = 0
    appendix_started = False

    for doc in docs:
        text = normalize_text(doc.page_content)
        if appendix_started:
            skipped += 1
            continue

        if is_noise_page(text):
            appendix_started = True
            skipped += 1
            continue

        main_docs.append(doc)

    return main_docs, skipped


def extract_article_sections(full_text: str) -> list[str]:
    pattern = re.compile(
        r"(第[一二三四五六七八九十]+条.*?)(?=第[一二三四五六七八九十]+条|$)",
        re.S,
    )
    return [normalize_text(match.group(1)) for match in pattern.finditer(full_text)]


def build_article_map(full_text: str) -> dict[str, str]:
    article_map = {}
    for section in extract_article_sections(full_text):
        match = re.match(r"(第[一二三四五六七八九十]+条)", section)
        if match:
            article_map[match.group(1)] = section
    return article_map


def extract_warning_sections(full_text: str) -> dict[str, str]:
    sections = {}
    heading_patterns = {
        "黄色预警": r"（一）\s*黄色预警",
        "橙色预警": r"（二）\s*橙色预警",
        "红色预警": r"（三）\s*红色预警",
    }
    ordered_labels = ["黄色预警", "橙色预警", "红色预警"]
    positions = []
    for label in ordered_labels:
        match = re.search(heading_patterns[label], full_text)
        if match:
            positions.append((match.start(), label))

    for idx, (start, label) in enumerate(positions):
        end = positions[idx + 1][0] if idx + 1 < len(positions) else len(full_text)
        section = normalize_text(full_text[start:end])
        if section:
            sections[label] = section
    return sections




def choose_priority_documents(query: str, documents: Iterable[Document]) -> list[Document]:
    query = normalize_text(query)
    priority_docs = []
    query_keywords = {
        "黄色预警": "黄色预警",
        "橙色预警": "橙色预警",
        "红色预警": "红色预警",
    }

    for label, keyword in query_keywords.items():
        if keyword in query and label in warning_section_lookup:
            priority_docs.append(warning_section_lookup[label])

    extra_keywords = []
    if any(token in query for token in ["负责", "谁负责", "委员会"]):
        extra_keywords.extend(["负责", "委员会", "制定"])
    if any(token in query for token in ["措施", "处理", "通知", "帮扶"]):
        extra_keywords.extend(["措施", "通知", "家长", "帮扶", "谈话"])
    if any(token in query for token in ["绩点", "必修", "预警", "不及格"]):
        extra_keywords.extend(["预警", "绩点", "不及格", "必修"])

    if extra_keywords:
        for doc in documents:
            content = doc.page_content
            if any(keyword in content for keyword in extra_keywords):
                priority_docs.append(doc)

    deduped = []
    seen = set()
    for doc in priority_docs:
        key = (doc.metadata.get("type"), doc.metadata.get("title"), doc.page_content)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(doc)
    return deduped


def build_knowledge_documents(docs: list[Document]) -> list[Document]:
    full_text = "\n".join(normalize_text(doc.page_content) for doc in docs)
    documents = []

    article_sections = extract_article_sections(full_text)
    for index, section in enumerate(article_sections, start=1):
        documents.append(
            Document(
                page_content=section,
                metadata={"type": "article", "title": f"article_{index}"},
            )
        )

    warning_sections = extract_warning_sections(full_text)
    warning_section_lookup.clear()
    for label, section in warning_sections.items():
        doc = Document(
            page_content=section,
            metadata={"type": "warning", "title": label},
        )
        documents.append(doc)
        warning_section_lookup[label] = doc

    if not documents:
        content = normalize_text(full_text)
        if content:
            documents.append(
                Document(
                    page_content=content,
                    metadata={"type": "full_text", "title": "full_text"},
                )
            )

    if not documents:
        raise ValueError("No usable knowledge documents were produced from the PDF.")
    return documents


def find_pdf_path() -> Path:
    for candidate in PREFERRED_PDF_PATHS:
        if candidate.exists():
            return candidate

    pdf_files = sorted(BASE_DIR.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(
            "No source PDF was found in the preferred paths or the project root."
        )
    return pdf_files[0]


def build_retriever() -> tuple[BM25Retriever, str]:
    global indexed_page_count, skipped_page_count, policy_text

    pdf_path = find_pdf_path()
    loader = PyPDFLoader(str(pdf_path))
    docs = loader.load()
    if not docs:
        raise ValueError("The PDF was loaded but did not produce any readable pages.")

    non_empty_docs = [doc for doc in docs if normalize_text(doc.page_content)]
    indexed_page_count = len(non_empty_docs)
    skipped_page_count = len(docs) - len(non_empty_docs)

    if not non_empty_docs:
        raise ValueError("All PDF pages were empty after extraction.")

    policy_text = "\n".join(normalize_text(doc.page_content) for doc in non_empty_docs)
    knowledge_documents = build_knowledge_documents(non_empty_docs)

    retriever = BM25Retriever.from_documents(knowledge_documents)
    retriever.k = 6
    return retriever, str(pdf_path)


def build_prompt(query: str, context: str) -> str:
    return f"""
你是“学业预警知识问答助手”。
请严格依据参考资料回答，不要编造，不要补充资料中没有的规则。

回答要求：
1. 优先直接回答问题。
2. 如果资料里没有答案，明确回答“根据提供的资料，我无法回答这个问题”。
3. 回答尽量简洁、准确、正式。
4. 如果问题是在给定条件下判断预警等级，请按照资料中的阈值比较后，给出能触发的最高等级预警，并说明依据。
5. 如果问题问“措施”“怎么办”“会如何处理”，优先引用资料中的处理流程或管理要求，不要自行补充学校未写明的措施。

【参考资料】
{context}

【问题】
{query}

【回答】
""".strip()


@app.on_event("startup")
async def startup_event() -> None:
    global bm25_retriever, llm, startup_error, source_pdf_name

    try:
        bm25_retriever, source_pdf_name = build_retriever()
        llm = Ollama(model=DEFAULT_OLLAMA_MODEL)
        startup_error = None
        print(
            f"Startup complete. Loaded source PDF: {source_pdf_name}. "
            f"LLM model: {DEFAULT_OLLAMA_MODEL}. "
            f"Indexed pages: {indexed_page_count}, skipped pages: {skipped_page_count}"
        )
    except Exception as exc:
        startup_error = str(exc)
        print(f"Startup initialization failed: {startup_error}")


@app.get("/", response_class=HTMLResponse)
async def get_index() -> str:
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
async def health() -> dict[str, str]:
    if startup_error:
        return {"status": "error", "message": startup_error}
    return {
        "status": "ok",
        "source": source_pdf_name or "unknown",
        "indexed_pages": str(indexed_page_count),
        "skipped_pages": str(skipped_page_count),
    }


@app.post("/api/chat")
async def chat(request: ChatRequest):
    if startup_error:
        return JSONResponse(status_code=500, content={"error": startup_error})
    if bm25_retriever is None or llm is None:
        return JSONResponse(status_code=500, content={"error": "System is not ready yet."})

    query = request.query.strip()
    if not query:
        return JSONResponse(status_code=400, content={"error": "Query cannot be empty."})

    try:

        retrieved_docs = bm25_retriever.invoke(query)
        prioritized_docs = choose_priority_documents(query, retrieved_docs)
        combined_docs = prioritized_docs + list(retrieved_docs)

        if not combined_docs:
            return {"answer": "根据提供的资料，我无法回答这个问题。", "context": ""}

        top_docs = []
        seen = set()
        for doc in combined_docs:
            key = (doc.metadata.get("type"), doc.metadata.get("title"), doc.page_content)
            if key in seen:
                continue
            seen.add(key)
            top_docs.append(doc)
            if len(top_docs) == 4:
                break

        context = "\n\n".join(doc.page_content for doc in top_docs)
        answer = llm.invoke(build_prompt(query, context))
        return {"answer": str(answer).strip(), "context": context}
    except Exception as exc:
        error_text = str(exc)
        if "connection refused" in error_text.lower() or "failed to connect" in error_text.lower():
            error_text = "Ollama is not reachable. Start Ollama and make sure model qwen3:0.6b is available."
        return JSONResponse(status_code=500, content={"error": error_text})


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
