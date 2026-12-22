import os
import re
import time
from typing import Generator
from google import genai
from google.genai import types

FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
]

NON_STUDY_KEYWORDS = (
    "domicile certificate",
    "nationality certificate",
    "leaving certificate",
    "school leaving",
    "bonafide certificate",
    "caste certificate",
    "income certificate",
    "birth certificate",
    "aadhaar",
    "unique identification authority",
    "permanent account number",
    "income tax department",
    "election commission of india",
    "driving licence",
    "passport",
    "ration card",
    "bank statement",
    "tax invoice",
    "electricity bill",
    "salary slip",
    "tehsildar",
    "sub-divisional magistrate",
    "executive magistrate",
)


def _call_with_retry(client: genai.Client, prompt: str, max_tokens: int = 2048) -> str:
    """Calls Gemini with automatic retry and fallback across models on transient 503/429 errors."""
    last_err = None
    for model_name in FALLBACK_MODELS:
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.2,
                        max_output_tokens=max_tokens,
                    ),
                )
                if response.text and response.text.strip():
                    return response.text.strip()
            except Exception as exc:
                last_err = exc
                err_str = str(exc)
                if any(code in err_str for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                    if attempt < 2:
                        time.sleep(2 ** (attempt + 1))
                        continue
                    break
                raise
    raise RuntimeError(f"Gemini API temporarily unavailable: {last_err}")


def is_study_or_syllabus_document(extracted_text: str, api_key: str = "") -> bool:
    """
    Returns True ONLY if the uploaded document is academic/educational
    (syllabus, lecture notes, textbook, question paper, lab manual, assignment, study material).
    Returns False for personal/government certificates (domicile, LC, ID cards, bills, etc.).
    """
    sample = extracted_text.strip()
    if not sample:
        return False

    lower_sample = sample[:4000].lower()
    if any(kw in lower_sample for kw in NON_STUDY_KEYWORDS):
        return False

    key = api_key or os.environ.get("GEMINI_API_KEY", "")
    if not key:
        study_hints = (
            "unit",
            "module",
            "syllabus",
            "chapter",
            "theorem",
            "definition",
            "algorithm",
            "equation",
            "exam",
            "marks",
            "course",
            "lecture",
            "objective",
            "outcomes",
        )
        return any(h in lower_sample for h in study_hints)

    client = genai.Client(api_key=key)
    prompt = f"""
Classify whether the document below is ACADEMIC STUDY MATERIAL (such as a university/school syllabus, lecture notes, textbook chapter, exam question paper, assignment, lab manual, or educational slide deck) OR a NON-STUDY DOCUMENT (such as a domicile certificate, leaving certificate, ID card, government certificate, receipt, invoice, resume, or personal record).

Reply with ONLY one word: STUDY or NON_STUDY.

DOCUMENT EXCERPT:
{sample[:3500]}
"""
    verdict = _call_with_retry(client, prompt, max_tokens=16).upper()
    return "NON_STUDY" not in verdict and "STUDY" in verdict


def extract_syllabus_units_ai(syllabus_text: str, api_key: str) -> list[str]:
    """Extracts clean unit/module headings from syllabus PDF text."""
    if not syllabus_text.strip():
        return []

    key = api_key or os.environ.get("GEMINI_API_KEY", "")
    if not key:
        matches = re.findall(
            r"(?:Unit|Module|Chapter)\s*[-–:]?\s*(?:[IVX]+|\d+)[^\n]*",
            syllabus_text,
            flags=re.IGNORECASE,
        )
        seen = []
        for m in matches:
            clean = m.strip()
            if clean and clean not in seen:
                seen.append(clean)
        return seen[:12]

    client = genai.Client(api_key=key)
    prompt = f"""
Extract all major Units / Modules / Chapters from the university syllabus below.
Return ONLY a clean newline-separated list of unit titles (e.g., "Unit 1: Laplace Transforms", "Unit 2: Fourier Series").
Do NOT include bullet numbers, markdown, or extra commentary.

SYLLABUS TEXT:
{syllabus_text[:15000]}
"""
    raw = _call_with_retry(client, prompt, max_tokens=1024)
    units = [
        re.sub(r"^[-*•\d.)\s]+", "", line).strip()
        for line in raw.splitlines()
        if line.strip()
    ]
    return units[:15]


def _stream_with_fallback(
    client: genai.Client,
    prompt: str,
    max_tokens: int = 8192,
) -> Generator[str, None, None]:
    """Streams response chunks with automatic model fallback if primary model returns 503/429."""
    last_err = None
    for model_name in FALLBACK_MODELS:
        for attempt in range(3):
            try:
                stream = client.models.generate_content_stream(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.35,
                        max_output_tokens=max_tokens,
                    ),
                )
                yielded_any = False
                for chunk in stream:
                    if chunk.text:
                        yielded_any = True
                        yield chunk.text
                if yielded_any:
                    return
            except Exception as exc:
                last_err = exc
                err_str = str(exc)
                if any(code in err_str for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                    if attempt < 2:
                        time.sleep(2 ** (attempt + 1))
                        continue
                    break
                raise
    raise RuntimeError(f"AI streaming error: {last_err}")


def stream_ai_study_pack(
    syllabus_text: str,
    notes_text: str,
    api_key: str,
    selected_unit: str,
    depth_mode: str = "Deep Dive (Every Point + Diagrams)",
) -> Generator[str, None, None]:
    """Streams comprehensive, subject-aware university study notes with 2-3 worked examples per math topic."""
    key = api_key or os.environ.get("GEMINI_API_KEY", "")
    client = genai.Client(api_key=key)

    notes_block = (
        f"\nREFERENCE STUDY NOTES:\n{notes_text[:18000]}\n"
        if notes_text.strip()
        else "\n(Generate complete, textbook-grade notes directly from the uploaded study material.)\n"
    )

    detail_instruction = (
        "Teach EVERY SINGLE subtopic in full university-exam depth. Leave nothing out."
        if "Deep Dive" in depth_mode
        else "Create a crisp, high-yield last-minute revision guide covering all key definitions, formulas/diagrams, worked examples, and expected exam questions."
    )

    prompt = f"""
You are an expert university engineering & mathematics professor creating high-scoring exam study notes.
TARGET SELECTION: {selected_unit}
MODE: {depth_mode} — {detail_instruction}

CRITICAL SUBJECT-ADAPTIVE FORMATTING RULES (FOLLOW STRICTLY):

1. **Detect the Subject Type First (Mathematics vs. Engineering/CS/Systems):**
   - **CASE A — IF the topic is Mathematics, Applied Math, Statistics, Probability, or Numerical Methods** (e.g., Laplace Transform, Fourier Series, Differential Equations, Calculus, Linear Algebra, Discrete Math, Complex Analysis, Numerical Techniques):
     * **DO NOT generate ASCII box flowcharts** (`+---+` or `| v`) and **NEVER put LaTeX commands (`\\int`, `\\frac`, `\\sum`) inside ` ```text ` code blocks!**
     * Instead, for **EVERY SINGLE subtopic / theorem / property** in the unit, include ALL 5 sections below:
       - **1. Core Concept & Intuitive Meaning**
       - **2. Mathematical Definition, Formula & Convergence Conditions** — Write clean native Markdown LaTeX using `$$...$$` on its own line for main equations and `$...$` inline for variables/conditions (e.g., `$$\\mathcal{{L}}\\{{f(t)\\}} = F(s) = \\int_0^\\infty e^{{-st}} f(t)\\,dt, \\quad \\text{{Re}}(s) > c$$`).
       - **3. Standard Formulas & Properties Reference Table** — Clean Markdown table of transforms, properties, or identities.
       - **4. Step-by-Step Worked University Exam Examples (MANDATORY: MINIMUM 2 TO 3 SOLVED EXAMPLES PER SUBTOPIC)** — You MUST write and solve **at least 2 to 3 distinct numerical problems** for every subtopic:
         * **Example 1 (Basic / Direct Formula Application — 2 to 4 Marks):** State the problem clearly, write the formula, show every intermediate algebraic/integration step, and bold the final answer.
         * **Example 2 (Moderate / Property-Based Problem — 5 to 6 Marks):** Combine 2 properties/theorems, show every step clearly without skipping algebra, and bold the final answer.
         * **Example 3 (University Exam Level / Tricky Problem — 8 to 10 Marks):** Solve a full exam-standard problem with boundary/initial conditions or multi-step simplification, and bold the final answer.
       - **5. Important University Exam Questions (2M / 5M / 10M)**

   - **CASE B — IF the topic is Computer Science, Electronics, Hardware, or Engineering Systems** (e.g., OS, DBMS, Networking, Architecture, Embedded Systems, Machine Learning):
     * Structure each subtopic using:
       - **1. Core Concept & Definition**
       - **2. Architecture / Workflow Diagram** — Draw a clean, **strictly vertical** ASCII block diagram inside a ` ```text ` block (`max 44 characters wide`, using `[Component Box]` and vertical `|` / `v` arrows — NEVER wide horizontal multi-column ASCII art that wraps).
       - **3. Step-by-Step Working Mechanism**
       - **4. Practical Example, Advantages & Limitations**
       - **5. Important University Exam Questions (2M / 5M / 10M)**

2. **Language Rule:**
   - Follow the requested Language specified in TARGET SELECTION (`English` or `Hindi (हिंदी)`). Keep technical terms, variable symbols, and LaTeX math notation standard and crystal clear.

SYLLABUS / STUDY CONTENT:
{syllabus_text[:20000]}
{notes_block}
"""
    return _stream_with_fallback(client, prompt, max_tokens=8192)


def stream_custom_doubt_answer(
    student_question: str,
    syllabus_text: str,
    notes_text: str,
    api_key: str,
) -> Generator[str, None, None]:
    """Streams a clear, subject-aware answer to any student question or numerical problem."""
    key = api_key or os.environ.get("GEMINI_API_KEY", "")
    client = genai.Client(api_key=key)

    context_parts = []
    if syllabus_text.strip():
        context_parts.append(f"SYLLABUS CONTEXT:\n{syllabus_text[:14000]}")
    if notes_text.strip():
        context_parts.append(f"NOTES CONTEXT:\n{notes_text[:14000]}")
    context_str = "\n\n".join(context_parts)

    prompt = f"""
You are an expert university professor solving a student's question or numerical problem in full exam-ready detail.

FORMATTING RULES:
- For **Mathematics / Numerical problems**:
  * Show the given data, state the formula in clean native LaTeX (`$$...$$`), show every algebraic/integration/derivation step clearly, and box/bold the final answer.
  * If the student asks to explain a math concept or theorem (rather than a single fixed numerical), include **2 to 3 complete step-by-step worked examples** (Basic, Moderate, and Exam-Level).
  * Do NOT use ASCII box flowcharts or put LaTeX inside ` ```text ` code blocks.
- For **Computer Science / Engineering / Code problems**:
  * Give a clear explanation, a clean vertical ASCII diagram (` ```text `, max 44 chars wide) if architectural, or clean runnable code with dry-run trace and complexity analysis.

{context_str}

STUDENT QUESTION:
{student_question}
"""
    return _stream_with_fallback(client, prompt, max_tokens=4096)