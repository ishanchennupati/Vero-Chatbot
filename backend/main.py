from fastapi import FastAPI
from pydantic import BaseModel
import time
import os
import asyncio
import uuid
from fastapi.responses import StreamingResponse

#memory
from services.memory import update_memory

#cache
from utils.cache import get_cache, set_cache

#logger
from utils.logger import logger, log_event

#llm service
from services.llm import ask_gemini, is_usable_ai_answer, llm, rewrite_query, stream_response, verify_answer

#web search
from services.web import search_web, build_web_context, format_web_fallback

##retrieval
from services.retrieval import find_top_k, build_context, refresh_data

#confidence
from utils.confidence import ai_confidence, web_confidence, hybrid_confidence

if os.getenv("DEBUG"):
    print("APP DB PATH:", os.path.abspath("chatbot.db"))


# -------------------------------
# 🔗 SOURCE EXTRACTOR  ← NEW
# -------------------------------
def extract_sources(web_results) -> list:
    """
    Extract {title, url} pairs from web search results.
    Handles different key names from different search providers.
    Adjust the .get() keys below to match your search_web() output.
    """
    if not web_results:
        return []
    sources = []
    for r in (web_results or [])[:4]:  # max 4 links shown in UI
        # Try common key names — adjust to match your provider
        title = (
            r.get("title") or
            r.get("name") or
            r.get("displayTitle") or
            "Source"
        )
        url = (
            r.get("url") or
            r.get("link") or
            r.get("href") or
            r.get("displayUrl") or
            r.get("canonicalUrl")
        )
        if url:
            sources.append({"title": str(title).strip(), "url": str(url).strip()})
    return sources


# -------------------------------
# 🚀 API
# -------------------------------
app = FastAPI()

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    query: str
    session_id: str

class LLMRequest(BaseModel):
    prompt: str

@app.post("/llm")
async def llm_test(request: LLMRequest):
    res = await asyncio.to_thread(llm.generate, request.prompt)
    return {"response": res}


@app.post("/refresh")
def refresh():
    try:
        refresh_data()
        return {"status": "success", "message": "Data refreshed"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    response = await chat(request)
    text = response["answer"]

    async def event_generator():
        async for chunk in stream_response(text):
            yield f"data: {chunk}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/chat")
async def chat(request: ChatRequest):
    request_id = str(uuid.uuid4())
    start_time = time.time()

    try:
        q   = request.query
        sid = request.session_id

        rewritten = await asyncio.to_thread(rewrite_query, q, sid)

        if rewritten == "LLM_UNAVAILABLE":
            query = q
        else:
            query = rewritten

        logger.info(f"[API] Incoming query: {q}")
        log_event("request_received", request_id, query=q)

        # CACHE
        cached = get_cache(query)
        if cached:
            log_event("cache_hit", request_id)
            logger.info(f"[API] Source: {cached['source']} | Confidence: {cached['confidence']}")
            # Ensure older cached entries still have a sources key
            cached.setdefault("sources", [])
            return cached

        log_event("cache_miss", request_id)

        final         = None
        source        = "none"
        confidence    = 0.0
        ai_error      = None
        ai_success    = False
        web_ai_success= False
        has_web       = False
        excel_found   = False
        web_results_store = []   # ← tracks web results for source extraction

        # ── STEP 1: Retrieve from Excel/DB ──────────────────────────────────

        results = await asyncio.to_thread(find_top_k, query)
        context, conf, results = await asyncio.to_thread(build_context, results)

        top_answers = [r[4] for r in results[:5]]

        ranking_prompt = f"""
        You are selecting the best answer for a question.

        Question:
        {query}

        Choose the BEST answer from the list below.

        Rules:
        - Pick only one
        - Return ONLY the answer text (no explanation)

        Options:
        {chr(10).join(f"{i+1}. {a}" for i,a in enumerate(top_answers))}
        """

        excel_found = bool(context)

        log_event(
            "retrieval_result",
            request_id,
            start_time=start_time,
            context_found=excel_found,
            confidence=conf
        )

        # ── STEP 2: Excel context found → pass to AI ────────────────────────
        if excel_found:

            if conf > 0.9 and len(results[0][3]) > 30:
                ai_answer = results[0][3]

            elif conf > 0.6:
                ai_answer = await asyncio.to_thread(
                    ask_gemini,
                    query,
                    sid,
                    ranking_prompt
                )

                if ai_answer == "LLM_UNAVAILABLE":
                    logger.warning("⚠️ LLM unavailable during re-ranking")
                    ai_answer = None

            else:
                ai_answer = await asyncio.to_thread(
                    ask_gemini,
                    query,
                    sid,
                    context,
                    "excel context"
                )

            if ai_answer == "LLM_UNAVAILABLE":
                logger.warning("⚠️ LLM unavailable, switching to web fallback")

                web_results = await asyncio.to_thread(search_web, query)
                web_results_store = web_results or []
                final = format_web_fallback(web_results)

                return {
                    "answer":     final,
                    "source":     "internet",
                    "confidence": 0.5,
                    "sources":    extract_sources(web_results_store),   # ← NEW
                }

            if ai_answer and "[AI_ERROR]" in ai_answer:
                ai_error  = ai_answer.replace("[AI_ERROR]", "").strip()
                ai_answer = None

            ai_success = is_usable_ai_answer(ai_answer)

            if ai_success and not verify_answer(query, ai_answer, context):
                logger.warning("⚠️ Answer failed verification")
                ai_success = False

            if excel_found and conf > 0.6 and not ai_success:
                top_answer = results[0][3] if results else context
                final      = f"{top_answer}"
                source     = "excel"
                confidence = conf

            log_event(
                "ai_response",
                request_id,
                start_time=start_time,
                ai_success=ai_success,
                ai_error=ai_error
            )

            if ai_success:#this is idk
                final      = ai_answer.strip()
                source     = "excel+ai"
                confidence = conf

        # ── STEP 3: No Excel context (or AI rejected it) → call AI directly ─
        if not final:
            ai_answer = await asyncio.to_thread(ask_gemini, query, sid)

            if ai_answer == "LLM_UNAVAILABLE":
                logger.warning("⚠️ LLM unavailable (direct AI), switching to web")

                web_results = await asyncio.to_thread(search_web, query)
                web_results_store = web_results or []
                final = format_web_fallback(web_results)

                return {
                    "answer":     final,
                    "source":     "internet",
                    "confidence": 0.5,
                    "sources":    extract_sources(web_results_store),   # ← NEW
                }

            if ai_answer and "[AI_ERROR]" in ai_answer:
                ai_error  = ai_answer.replace("[AI_ERROR]", "").strip()
                ai_answer = None

            ai_success = is_usable_ai_answer(ai_answer)

            if ai_success and not verify_answer(query, ai_answer):
                logger.warning("⚠️ Direct AI answer failed verification")
                ai_success = False

            log_event(
                "ai_response",
                request_id,
                start_time=start_time,
                ai_success=ai_success,
                ai_error=ai_error
            )

            if ai_success:
                final      = ai_answer.strip()
                source     = "ai"
                confidence = ai_confidence(final)

        # ── STEP 4: AI failed → search web, pass to AI ──────────────────────
        if not final:
            web_results = await asyncio.to_thread(search_web, query)
            web_results_store = web_results or []                        # ← capture
            has_web     = bool(web_results)
            web_context = build_web_context(web_results)

            log_event(
                "web_used",
                request_id,
                start_time=start_time,
                has_web=has_web,
                web_results=len(web_results) if web_results else 0
            )

            if has_web and web_context:
                web_ai_answer = await asyncio.to_thread(
                    ask_gemini,
                    query,
                    sid,
                    web_context,
                    "web context"
                )

                if web_ai_answer == "LLM_UNAVAILABLE":
                    logger.warning("⚠️ LLM unavailable during web AI")

                    final      = format_web_fallback(web_results)
                    source     = "internet"
                    confidence = web_confidence(web_results)

                    return {
                        "answer":     final,
                        "source":     source,
                        "confidence": confidence,
                        "sources":    extract_sources(web_results_store),   # ← NEW
                    }

                if web_ai_answer and "[AI_ERROR]" in web_ai_answer:
                    ai_error      = web_ai_answer.replace("[AI_ERROR]", "").strip()
                    web_ai_answer = None

                web_ai_success = is_usable_ai_answer(web_ai_answer)

                if web_ai_success and not verify_answer(query, web_ai_answer, web_context):
                    logger.warning("⚠️ Web AI answer failed verification")
                    web_ai_success = False

                log_event(
                    "web_ai_response",
                    request_id,
                    start_time=start_time,
                    web_ai_success=web_ai_success,
                    ai_error=ai_error
                )

                if web_ai_success:
                    final      = web_ai_answer.strip()
                    source     = "internet+ai"
                    confidence = hybrid_confidence(final, web_results)

            # ── STEP 5: AI+web failed → return raw web snippets ─────────────
            if not final and has_web:
                final = format_web_fallback(web_results)
                if final:
                    source     = "internet"
                    confidence = web_confidence(web_results)

        # ── STEP 6: Everything failed ────────────────────────────────────────
        if not final:
            final      = "No reliable answer found."
            source     = "none"
            confidence = 0.0

        log_event(
            "source_decision",
            request_id,
            start_time=start_time,
            ai_success=ai_success,
            has_web=has_web,
            web_ai_success=web_ai_success,
            excel_found=excel_found,
            final_source=source
        )

        # MEMORY
        await asyncio.to_thread(update_memory, sid, q, final)

        logger.info(f"[API] Source: {source} | Confidence: {confidence}")

        response = {
            "answer":     final,
            "source":     source,
            "confidence": confidence,
            "sources":    extract_sources(web_results_store),   # ← NEW: always present
        }

        set_cache(query, response)

        log_event(
            "response_sent",
            request_id,
            start_time=start_time,
            source=source,
            confidence=confidence,
            answer_length=len(final)
        )

        return response

    except Exception as e:
        logger.error(f"[API ERROR] {e}")
        log_event("error", request_id, error=str(e))
        return {
            "error":      "Internal server error",
            "sources":    [],                                    # ← always include key
        }