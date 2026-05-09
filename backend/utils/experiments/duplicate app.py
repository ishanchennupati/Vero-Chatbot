from fastapi import FastAPI
from pydantic import BaseModel
import pandas as pd
from ddgs import DDGS
import google.generativeai as genai
import time
import logging
from dotenv import load_dotenv
import os
import numpy as np
import asyncio
import uuid
import json

from rapidfuzz import fuzz
from sentence_transformers import SentenceTransformer





# -------------------------------
# 🧠 MEMORY STORE
# -------------------------------
memory_store = {}

def get_memory(session_id):
    return memory_store.get(session_id, [])

def update_memory(session_id, user, bot):
    memory_store.setdefault(session_id, [])
    memory_store[session_id].append({"user": user, "bot": bot})
    memory_store[session_id] = memory_store[session_id][-3:]


# -------------------------------
# ⚡ CACHE
# -------------------------------
response_cache = {}
CACHE_TTL = 600

def get_cache(key):
    entry = response_cache.get(key)
    if not entry:
        return None

    value, ts = entry
    if time.time() - ts > CACHE_TTL:
        logger.info(f"[CACHE] Expired: {key}")
        del response_cache[key]
        return None

    logger.info(f"[CACHE] HIT: {key}")
    return value

def set_cache(key, value):
    response_cache[key] = (value, time.time())
    logger.info(f"[CACHE] STORED: {key}")


# -------------------------------
# 🧾 LOGGING
# -------------------------------
logger = logging.getLogger("chatbot")
logger.setLevel(logging.DEBUG)

formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

file_handler = logging.FileHandler("chatbot.log")
console_handler = logging.StreamHandler()

file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

logger.addHandler(file_handler)
logger.addHandler(console_handler)

def log_event(event, request_id, start_time=None, **kwargs):
    log_data = {
        "event": event,
        "request_id": request_id,
        **kwargs
    }

    if start_time is not None:
        log_data["time_ms"] = int((time.time() - start_time) * 1000)

    logger.info(json.dumps(log_data))


# -------------------------------
# 🔐 ENV
# -------------------------------
load_dotenv()
api_key = os.getenv("API_KEY")

if not api_key:
    logger.critical("API key missing")
    exit()

genai.configure(api_key=api_key)
model = genai.GenerativeModel("models/gemini-2.5-flash")

class LLMService:
    def __init__(self, model):
        self.model = model

    def generate(self, prompt: str):
        try:
            res = self.model.generate_content(prompt)
            return res.text if res and res.text else None
        except Exception as e:
            logger.error(f"[LLM ERROR] {e}")
            return None


# initialize once
llm = LLMService(model)




# -------------------------------
# 📊 DATA
# -------------------------------
df = pd.read_excel("data.xlsx")


# -------------------------------
# 🔍 CLEAN
# -------------------------------
def clean_text(text):
    return " ".join(text.lower().strip().split())


# -------------------------------
# 🔥 EMBEDDINGS
# -------------------------------
embedder = SentenceTransformer("all-MiniLM-L6-v2")

questions = [clean_text(str(q)) for q in df['question']]
question_embeddings = embedder.encode(questions)


# -------------------------------
# 🔥 HYBRID SCORE
# -------------------------------
def hybrid_score(query, question, query_emb, question_emb):
    fuzzy = fuzz.ratio(query, question) / 100
    semantic = np.dot(query_emb, question_emb) / (
        np.linalg.norm(query_emb) * np.linalg.norm(question_emb)
    )
    final = 0.5 * fuzzy + 0.5 * semantic
    return final, fuzzy, semantic


def compute_confidence(final, fuzzy, semantic):
    return float(max(0, min(1, 0.5*final + 0.25*fuzzy + 0.25*semantic)))


# -------------------------------
# 🔥 RETRIEVAL
# -------------------------------
def find_top_k(query, k=3):
    logger.info(f"[Top-K] Query: {query}")

    query = clean_text(query)
    q_emb = embedder.encode(query)

    scores = []
    for i, emb in enumerate(question_embeddings):
        final, fuzzy, semantic = hybrid_score(query, questions[i], q_emb, emb)

        logger.debug(
            f"{questions[i]} → final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
        )

        scores.append((final, fuzzy, semantic, df.iloc[i]['answer']))

    scores.sort(reverse=True, key=lambda x: x[0])
    return scores[:k]


def build_context(results):
    logger.info("[Context] Building")

    context = ""
    max_conf = 0

    for final, fuzzy, semantic, ans in results:
        if final > 0.4 or fuzzy > 0.6 or semantic > 0.5:
            context += f"- {ans}\n"

            conf = compute_confidence(final, fuzzy, semantic)
            max_conf = max(max_conf, conf)

            logger.debug(
                f"[SELECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic} | conf:{conf}"
            )
        else:
            logger.debug(
                f"[REJECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
            )

    if not context:
        logger.warning("[Context] Empty")

    return context.strip(), max_conf, results



# -------------------------------
# 🌐 WEB
# -------------------------------
def search_web(query):
    logger.info(f"[Web] Query: {query}")

    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5))

        cleaned = []
        for result in results:
            body = result.get("body", "").strip()
            if not body or len(body) > 500:
                continue

            cleaned.append({
                "title": result.get("title", "").strip(),
                "href": result.get("href", "").strip(),
                "body": body
            })

        return cleaned[:3]

    except Exception as e:
        logger.error(f"[Web] {e}")
        return []


def build_web_context(results):
    if not results:
        return ""

    context = ""
    for i, result in enumerate(results, start=1):
        title = result.get("title") or "Untitled"
        body = result.get("body") or ""
        href = result.get("href") or ""
        context += f"{i}. {title}\n{body}\nURL: {href}\n\n"

    return context.strip()


def format_web_fallback(results):
    snippets = []
    for result in results[:2]:
        title = result.get("title") or "Web result"
        body = result.get("body") or ""
        href = result.get("href") or ""

        if href:
            snippets.append(f"{title}: {body}\nSource: {href}")
        else:
            snippets.append(f"{title}: {body}")

    return "\n\n".join(snippets).strip()


# -------------------------------
# 🧠 REWRITE
# -------------------------------
def rewrite_query(query, session_id):
    logger.info(f"[Rewrite] Original: {query}")

    memory = get_memory(session_id)
    if not memory:
        return query

    history = "\n".join(
        f"User: {m['user']}\nBot: {m['bot']}" for m in memory
    )

    prompt = f"""
You are a query rewriting assistant.

Your task:
Convert the user's question into a clear, complete, standalone question.

STRICT RULES:
- Output ONLY one rewritten question
- Do NOT explain anything
- Do NOT return multiple versions
- Do NOT add extra text
- Resolve references like "him", "that", "it" using conversation
- If already clear, return as is

Conversation History:
{history}

User Query:
{query}

Final Rewritten Question:
"""

    try:
        res = llm.generate(prompt)
        if not res:
            return query
        return res.strip()
    except:
        return query


# -------------------------------
# 🤖 GEMINI
# -------------------------------
def is_usable_ai_answer(answer):
    if not answer:
        return False

    cleaned = answer.strip()
    if len(cleaned) < 20:
        return False

    weak_signals = [
        "not enough information",
        "i don't have enough information",
        "i do not have enough information",
        "i'm not sure",
        "i am not sure",
        "i cannot answer",
        "i can't answer",
        "unable to answer",
        "no reliable answer",
        "not able to fetch",
        "not available",
        "not provided",
        "unknown",
        "NOT_ENOUGH_INFORMATION"
    ]

    lowered = cleaned.lower()
    return not any(signal.lower() in lowered for signal in weak_signals)


def ask_gemini(query, session_id, context=None, context_label="Context"):
    logger.info("[Gemini] Call")

    memory = get_memory(session_id)

    history = "\n".join(
        f"User: {m['user']}\nBot: {m['bot']}" for m in memory
    )

    if context and len(context.strip()) >= 20:
        context_section = f"""
Use the {context_label} below only if it is relevant to the user's question.
If the context is relevant, combine it with your own reasoning into one concise answer.

{context_label.title()}:
{context}
"""
    else:
        context_section = """
No external context is available.
Answer from your own knowledge only when you are confident.
"""

    prompt = f"""
You are Vero, an intelligent and concise AI assistant.

INSTRUCTIONS:
- Do NOT repeat the question
- Be direct and helpful
- If the answer requires current/live information that you cannot verify, say NOT_ENOUGH_INFORMATION
- Do NOT hallucinate unknown facts
- If unsure, say NOT_ENOUGH_INFORMATION
- Do NOT add source tags

Conversation History:
{history}

{context_section}

User Question:
{query}

Final Answer:
"""

    try:
        res = llm.generate(prompt)
        if not res:
            return None
        return res
    except Exception as e:
        logger.error(f"[Gemini ERROR] {str(e)}")

        # return error info so caller knows why it failed
        return f"[AI_ERROR] {str(e)}"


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


@app.post("/chat")
async def chat(request: ChatRequest):
    request_id = str(uuid.uuid4())
    start_time = time.time()

    try:
        q = request.query
        sid = request.session_id

        logger.info(f"[API] Incoming query: {q}")
        log_event("request_received", request_id, query=q)

        # REWRITE
        query = await asyncio.to_thread(rewrite_query, q, sid)
        log_event("query_rewritten", request_id, rewritten_query=query)

        # CACHE
        cached = get_cache(query)
        if cached:
            log_event("cache_hit", request_id)
            logger.info(f"[API] Source: {cached['source']} | Confidence: {cached['confidence']}")
            return cached

        log_event("cache_miss", request_id)

        final = None
        source = "none"
        confidence = 0.0
        ai_error = None
        ai_success = False
        web_ai_success = False
        has_web = False
        excel_found = False

        # CHANGED: Excel is checked first and wins immediately when context exists.
        results = await asyncio.to_thread(find_top_k, query)
        context, conf, results = await asyncio.to_thread(build_context, results)
        excel_found = bool(context)

        log_event(
            "retrieval_result",
            request_id,
            start_time=start_time,
            context_found=excel_found,
            confidence=conf
        )

        # CHANGED: Return Excel immediately; do not call AI or web when Excel has context.
        if context:
            final = context
            source = "excel"
            confidence = conf

        # CHANGED: If Excel fails, call AI without context.
        if not final:
            ai_answer = await asyncio.to_thread(ask_gemini, query, sid)

            if ai_answer and "[AI_ERROR]" in ai_answer:
                ai_error = ai_answer.replace("[AI_ERROR]", "").strip()
                ai_answer = None

            # CHANGED: AI failure is only None, empty, or shorter than 20 chars.
            ai_success = bool(ai_answer and len(ai_answer.strip()) >= 20)

            log_event(
                "ai_response",
                request_id,
                start_time=start_time,
                ai_success=ai_success,
                ai_error=ai_error
            )

            if ai_success:
                final = ai_answer.strip()
                source = "ai"
                confidence = 0.7

        # CHANGED: If direct AI fails, search web and ask AI again with web context.
        if not final:
            web_results = await asyncio.to_thread(search_web, query)
            has_web = bool(web_results)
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

                if web_ai_answer and "[AI_ERROR]" in web_ai_answer:
                    ai_error = web_ai_answer.replace("[AI_ERROR]", "").strip()
                    web_ai_answer = None

                # CHANGED: AI failure is only None, empty, or shorter than 20 chars.
                web_ai_success = bool(web_ai_answer and len(web_ai_answer.strip()) >= 20)

                log_event(
                    "web_ai_response",
                    request_id,
                    start_time=start_time,
                    web_ai_success=web_ai_success,
                    ai_error=ai_error
                )

                if web_ai_success:
                    final = web_ai_answer.strip()
                    source = "internet+ai"
                    confidence = 0.75

            # CHANGED: If AI with web still fails, return web response when available.
            if not final and has_web:
                final = format_web_fallback(web_results)
                if final:
                    source = "internet"
                    confidence = 0.55

        # CHANGED: Final fallback only when Excel, AI, and web all fail.
        if not final:
            final = "No reliable answer found."
            source = "none"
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
            "answer": final,
            "source": source,
            "confidence": confidence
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
        return {"error": "Internal server error"}


# from fastapi import FastAPI
# from pydantic import BaseModel
# import pandas as pd
# from ddgs import DDGS
# import google.generativeai as genai
# import time
# import logging
# from dotenv import load_dotenv
# import os
# import numpy as np
# import asyncio
# import uuid
# import json

# from rapidfuzz import fuzz
# from sentence_transformers import SentenceTransformer





# # -------------------------------
# # 🧠 MEMORY STORE
# # -------------------------------
# memory_store = {}

# def get_memory(session_id):
#     return memory_store.get(session_id, [])

# def update_memory(session_id, user, bot):
#     memory_store.setdefault(session_id, [])
#     memory_store[session_id].append({"user": user, "bot": bot})
#     memory_store[session_id] = memory_store[session_id][-3:]


# # -------------------------------
# # ⚡ CACHE
# # -------------------------------
# response_cache = {}
# CACHE_TTL = 600

# def get_cache(key):
#     entry = response_cache.get(key)
#     if not entry:
#         return None

#     value, ts = entry
#     if time.time() - ts > CACHE_TTL:
#         logger.info(f"[CACHE] Expired: {key}")
#         del response_cache[key]
#         return None

#     logger.info(f"[CACHE] HIT: {key}")
#     return value

# def set_cache(key, value):
#     response_cache[key] = (value, time.time())
#     logger.info(f"[CACHE] STORED: {key}")


# # -------------------------------
# # 🧾 LOGGING
# # -------------------------------
# logger = logging.getLogger("chatbot")
# logger.setLevel(logging.DEBUG)

# formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

# file_handler = logging.FileHandler("chatbot.log")
# console_handler = logging.StreamHandler()

# file_handler.setFormatter(formatter)
# console_handler.setFormatter(formatter)

# logger.addHandler(file_handler)
# logger.addHandler(console_handler)

# def log_event(event, request_id, start_time=None, **kwargs):
#     log_data = {
#         "event": event,
#         "request_id": request_id,
#         **kwargs
#     }

#     if start_time is not None:
#         log_data["time_ms"] = int((time.time() - start_time) * 1000)

#     logger.info(json.dumps(log_data))


# # -------------------------------
# # 🔐 ENV
# # -------------------------------
# load_dotenv()
# api_key = os.getenv("API_KEY")

# if not api_key:
#     logger.critical("API key missing")
#     exit()

# genai.configure(api_key=api_key)
# model = genai.GenerativeModel("models/gemini-2.5-flash")

# class LLMService:
#     def __init__(self, model):
#         self.model = model

#     def generate(self, prompt: str):
#         try:
#             res = self.model.generate_content(prompt)
#             return res.text if res and res.text else None
#         except Exception as e:
#             logger.error(f"[LLM ERROR] {e}")
#             return None


# # initialize once
# llm = LLMService(model)




# # -------------------------------
# # 📊 DATA
# # -------------------------------
# df = pd.read_excel("data.xlsx")


# # -------------------------------
# # 🔍 CLEAN
# # -------------------------------
# def clean_text(text):
#     return " ".join(text.lower().strip().split())


# # -------------------------------
# # 🔥 EMBEDDINGS
# # -------------------------------
# embedder = SentenceTransformer("all-MiniLM-L6-v2")

# questions = [clean_text(str(q)) for q in df['question']]
# question_embeddings = embedder.encode(questions)


# # -------------------------------
# # 🔥 HYBRID SCORE
# # -------------------------------
# def hybrid_score(query, question, query_emb, question_emb):
#     fuzzy = fuzz.ratio(query, question) / 100
#     semantic = np.dot(query_emb, question_emb) / (
#         np.linalg.norm(query_emb) * np.linalg.norm(question_emb)
#     )
#     final = 0.5 * fuzzy + 0.5 * semantic
#     return final, fuzzy, semantic


# def compute_confidence(final, fuzzy, semantic):
#     return float(max(0, min(1, 0.5*final + 0.25*fuzzy + 0.25*semantic)))


# # -------------------------------
# # 🔥 RETRIEVAL
# # -------------------------------
# def find_top_k(query, k=3):
#     logger.info(f"[Top-K] Query: {query}")

#     query = clean_text(query)
#     q_emb = embedder.encode(query)

#     scores = []
#     for i, emb in enumerate(question_embeddings):
#         final, fuzzy, semantic = hybrid_score(query, questions[i], q_emb, emb)

#         logger.debug(
#             f"{questions[i]} → final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
#         )

#         scores.append((final, fuzzy, semantic, df.iloc[i]['answer']))

#     scores.sort(reverse=True, key=lambda x: x[0])
#     return scores[:k]


# def build_context(results):
#     logger.info("[Context] Building")

#     context = ""
#     max_conf = 0

#     for final, fuzzy, semantic, ans in results:
#         if final > 0.4 or fuzzy > 0.6 or semantic > 0.5:
#             context += f"- {ans}\n"

#             conf = compute_confidence(final, fuzzy, semantic)
#             max_conf = max(max_conf, conf)

#             logger.debug(
#                 f"[SELECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic} | conf:{conf}"
#             )
#         else:
#             logger.debug(
#                 f"[REJECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
#             )

#     if not context:
#         logger.warning("[Context] Empty")

#     return context.strip(), max_conf, results



# # -------------------------------
# # 🌐 WEB
# # -------------------------------
# def search_web(query):
#     logger.info(f"[Web] Query: {query}")

#     try:
#         with DDGS() as ddgs:
#             results = list(ddgs.text(query, max_results=5))

#         cleaned = [r['body'] for r in results if len(r['body']) < 300]

#         return "\n".join(cleaned[:2])

#     except Exception as e:
#         logger.error(f"[Web] {e}")
#         return ""


# # -------------------------------
# # 🧠 REWRITE
# # -------------------------------
# def rewrite_query(query, session_id):
#     logger.info(f"[Rewrite] Original: {query}")

#     memory = get_memory(session_id)
#     if not memory:
#         return query

#     history = "\n".join(
#         f"User: {m['user']}\nBot: {m['bot']}" for m in memory
#     )

#     prompt = f"""
# You are a query rewriting assistant.

# Your task:
# Convert the user's question into a clear, complete, standalone question.

# STRICT RULES:
# - Output ONLY one rewritten question
# - Do NOT explain anything
# - Do NOT return multiple versions
# - Do NOT add extra text
# - Resolve references like "him", "that", "it" using conversation
# - If already clear, return as is

# Conversation History:
# {history}

# User Query:
# {query}

# Final Rewritten Question:
# """

#     try:
#         res = llm.generate(prompt)
#         if not res:
#             return query
#         return res.strip()
#     except:
#         return query


# # -------------------------------
# # 🤖 GEMINI
# # -------------------------------
# def ask_gemini(query, context, session_id):
#     logger.info("[Gemini] Call")

#     memory = get_memory(session_id)

#     history = "\n".join(
#         f"User: {m['user']}\nBot: {m['bot']}" for m in memory
#     )

#     if not context or len(context.strip()) < 20:
#         context = "No reliable context"

#     prompt = f"""
# You are Vero, an intelligent and concise AI assistant.

# INSTRUCTIONS:
# - Do NOT repeat the question
# - Prefer Context over general knowledge
# - If context is insufficient, use your knowledge carefully
# - Do NOT hallucinate unknown facts
# - If unsure, say you don't have enough information

# SOURCE TAG RULE (STRICT):
# - If you used the provided Context, add [USED_WEB] at the end
# - If you answered without using Context, add [AI_ONLY] at the end

# Conversation History:
# {history}

# Context:
# {context}

# User Question:
# {query}

# Final Answer:
# """

#     try:
#         res = llm.generate(prompt)
#         if not res:
#             return None
#         return res
#     except Exception as e:
#         logger.error(f"[Gemini ERROR] {str(e)}")

#         # return error info so caller knows why it failed
#         return f"[AI_ERROR] {str(e)}"


# # -------------------------------
# # 🚀 API
# # -------------------------------
# app = FastAPI()

# from fastapi.middleware.cors import CORSMiddleware

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# class ChatRequest(BaseModel):
#     query: str
#     session_id: str

# class LLMRequest(BaseModel):
#     prompt: str

# @app.post("/llm")
# async def llm_test(request: LLMRequest):
#     res = await asyncio.to_thread(llm.generate, request.prompt)
#     return {"response": res}


# @app.post("/chat")
# async def chat(request: ChatRequest):
#     request_id = str(uuid.uuid4())
#     start_time = time.time()

#     try:
#         q = request.query
#         sid = request.session_id

#         logger.info(f"[API] Incoming query: {q}")
#         log_event("request_received", request_id, query=q)

#         # REWRITE
#         query = await asyncio.to_thread(rewrite_query, q, sid)
#         log_event("query_rewritten", request_id, rewritten_query=query)

#         # CACHE
#         cached = get_cache(query)
#         if cached:
#             log_event("cache_hit", request_id)
#             logger.info(f"[API] Source: {cached['source']} | Confidence: {cached['confidence']}")
#             return cached

#         log_event("cache_miss", request_id)

#         # RETRIEVAL
#         results = await asyncio.to_thread(find_top_k, query)
#         context, conf, results = await asyncio.to_thread(build_context, results)

#         log_event(
#             "retrieval_result",
#             request_id,
#             start_time=start_time,
#             context_found=bool(context),
#             confidence=conf
#         )

#         if context:
#             response = {"answer": context, "source": "excel", "confidence": conf}
#             set_cache(query, response)
#             return response

#         # WEB
#         web_data = await asyncio.to_thread(search_web, query)
#         has_web = bool(web_data)

#         log_event(
#             "web_used",
#             request_id,
#             start_time=start_time,
#             has_web=has_web,
#             web_length=len(web_data) if web_data else 0
#         )

#         # AI
#         final = await asyncio.to_thread(ask_gemini, query, web_data, sid)

#         ai_error = None

#         if final and "[AI_ERROR]" in final:
#             ai_success = False
#             ai_error = final.replace("[AI_ERROR]", "").strip()
#             final = None
#         else:
#             ai_success = bool(final)

#         # detect if AI used web
#         ai_used_web = False
#         if ai_success:
#             if "[USED_WEB]" in final:
#                 ai_used_web = True

#             final = final.replace("[USED_WEB]", "").replace("[AI_ONLY]", "").strip()

#         log_event(
#             "ai_response",
#             request_id,
#             start_time=start_time,
#             ai_success=ai_success,
#             ai_used_web=ai_used_web,
#             ai_error=ai_error
#         )

#         # fallback
#         if not ai_success:
#             if has_web:
#                 final = web_data
#             else:
#                 final = "No reliable answer found."

#         # SOURCE
#         if ai_success:
#             if ai_used_web:
#                 source = "internet+ai"
#             else:
#                 source = "ai"
#         elif has_web:
#             source = "internet"
#         else:
#             source = "excel"

#         log_event(
#             "source_decision",
#             request_id,
#             start_time=start_time,
#             has_web=has_web,
#             ai_success=ai_success,
#             ai_used_web=ai_used_web,
#             final_source=source
#         )
#         # MEMORY
#         await asyncio.to_thread(update_memory, sid, q, final)

#         # CONFIDENCE
#         if results:
#             best = results[0]
#             confidence = compute_confidence(best[0], best[1], best[2]) * 0.6
#         else:
#             confidence = 0.3

#         logger.info(f"[API] Source: {source} | Confidence: {confidence}")

#         response = {
#             "answer": final,
#             "source": source,
#             "confidence": confidence
#         }

#         set_cache(query, response)

#         log_event(
#             "response_sent",
#             request_id,
#             start_time=start_time,
#             source=source,
#             confidence=confidence,
#             answer_length=len(final)
#         )

#         return response

#     except Exception as e:
#         logger.error(f"[API ERROR] {e}")
#         log_event("error", request_id, error=str(e))
#         return {"error": "Internal server error"}

# from fastapi import FastAPI
# from pydantic import BaseModel
# import pandas as pd
# from ddgs import DDGS
# import google.generativeai as genai
# import time
# import logging
# from dotenv import load_dotenv
# import os
# import numpy as np
# import asyncio
# import uuid
# import json

# from rapidfuzz import fuzz
# from sentence_transformers import SentenceTransformer





# # -------------------------------
# # 🧠 MEMORY STORE
# # -------------------------------
# memory_store = {}

# def get_memory(session_id):
#     return memory_store.get(session_id, [])

# def update_memory(session_id, user, bot):
#     memory_store.setdefault(session_id, [])
#     memory_store[session_id].append({"user": user, "bot": bot})
#     memory_store[session_id] = memory_store[session_id][-3:]


# # -------------------------------
# # ⚡ CACHE
# # -------------------------------
# response_cache = {}
# CACHE_TTL = 600

# def get_cache(key):
#     entry = response_cache.get(key)
#     if not entry:
#         return None

#     value, ts = entry
#     if time.time() - ts > CACHE_TTL:
#         logger.info(f"[CACHE] Expired: {key}")
#         del response_cache[key]
#         return None

#     logger.info(f"[CACHE] HIT: {key}")
#     return value

# def set_cache(key, value):
#     response_cache[key] = (value, time.time())
#     logger.info(f"[CACHE] STORED: {key}")


# # -------------------------------
# # 🧾 LOGGING
# # -------------------------------
# logger = logging.getLogger("chatbot")
# logger.setLevel(logging.DEBUG)

# formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

# file_handler = logging.FileHandler("chatbot.log")
# console_handler = logging.StreamHandler()

# file_handler.setFormatter(formatter)
# console_handler.setFormatter(formatter)

# logger.addHandler(file_handler)
# logger.addHandler(console_handler)

# def log_event(event, request_id, start_time=None, **kwargs):
#     log_data = {
#         "event": event,
#         "request_id": request_id,
#         **kwargs
#     }

#     if start_time is not None:
#         log_data["time_ms"] = int((time.time() - start_time) * 1000)

#     logger.info(json.dumps(log_data))


# # -------------------------------
# # 🔐 ENV
# # -------------------------------
# load_dotenv()
# api_key = os.getenv("API_KEY")

# if not api_key:
#     logger.critical("API key missing")
#     exit()

# genai.configure(api_key=api_key)
# model = genai.GenerativeModel("models/gemini-2.5-flash")

# class LLMService:
#     def __init__(self, model):
#         self.model = model

#     def generate(self, prompt: str):
#         try:
#             res = self.model.generate_content(prompt)
#             return res.text if res and res.text else None
#         except Exception as e:
#             logger.error(f"[LLM ERROR] {e}")
#             return None


# # initialize once
# llm = LLMService(model)




# # -------------------------------
# # 📊 DATA
# # -------------------------------
# df = pd.read_excel("data.xlsx")


# # -------------------------------
# # 🔍 CLEAN
# # -------------------------------
# def clean_text(text):
#     return " ".join(text.lower().strip().split())


# # -------------------------------
# # 🔥 EMBEDDINGS
# # -------------------------------
# embedder = SentenceTransformer("all-MiniLM-L6-v2")

# questions = [clean_text(str(q)) for q in df['question']]
# question_embeddings = embedder.encode(questions)


# # -------------------------------
# # 🔥 HYBRID SCORE
# # -------------------------------
# def hybrid_score(query, question, query_emb, question_emb):
#     fuzzy = fuzz.ratio(query, question) / 100
#     semantic = np.dot(query_emb, question_emb) / (
#         np.linalg.norm(query_emb) * np.linalg.norm(question_emb)
#     )
#     final = 0.5 * fuzzy + 0.5 * semantic
#     return final, fuzzy, semantic


# def compute_confidence(final, fuzzy, semantic):
#     return float(max(0, min(1, 0.5*final + 0.25*fuzzy + 0.25*semantic)))


# # -------------------------------
# # 🔥 RETRIEVAL
# # -------------------------------
# def find_top_k(query, k=3):
#     logger.info(f"[Top-K] Query: {query}")

#     query = clean_text(query)
#     q_emb = embedder.encode(query)

#     scores = []
#     for i, emb in enumerate(question_embeddings):
#         final, fuzzy, semantic = hybrid_score(query, questions[i], q_emb, emb)

#         logger.debug(
#             f"{questions[i]} → final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
#         )

#         scores.append((final, fuzzy, semantic, df.iloc[i]['answer']))

#     scores.sort(reverse=True, key=lambda x: x[0])
#     return scores[:k]


# def build_context(results):
#     logger.info("[Context] Building")

#     context = ""
#     max_conf = 0

#     for final, fuzzy, semantic, ans in results:
#         if final > 0.4 or fuzzy > 0.6 or semantic > 0.5:
#             context += f"- {ans}\n"

#             conf = compute_confidence(final, fuzzy, semantic)
#             max_conf = max(max_conf, conf)

#             logger.debug(
#                 f"[SELECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic} | conf:{conf}"
#             )
#         else:
#             logger.debug(
#                 f"[REJECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
#             )

#     if not context:
#         logger.warning("[Context] Empty")

#     return context.strip(), max_conf, results



# # -------------------------------
# # 🌐 WEB
# # -------------------------------
# def search_web(query):
#     logger.info(f"[Web] Query: {query}")

#     try:
#         with DDGS() as ddgs:
#             results = list(ddgs.text(query, max_results=5))

#         cleaned = []
#         for result in results:
#             body = result.get("body", "").strip()
#             if not body or len(body) > 500:
#                 continue

#             cleaned.append({
#                 "title": result.get("title", "").strip(),
#                 "href": result.get("href", "").strip(),
#                 "body": body
#             })

#         return cleaned[:3]

#     except Exception as e:
#         logger.error(f"[Web] {e}")
#         return []


# def build_web_context(results):
#     if not results:
#         return ""

#     context = ""
#     for i, result in enumerate(results, start=1):
#         title = result.get("title") or "Untitled"
#         body = result.get("body") or ""
#         href = result.get("href") or ""
#         context += f"{i}. {title}\n{body}\nURL: {href}\n\n"

#     return context.strip()


# def format_web_fallback(results):
#     snippets = []
#     for result in results[:2]:
#         title = result.get("title") or "Web result"
#         body = result.get("body") or ""
#         href = result.get("href") or ""

#         if href:
#             snippets.append(f"{title}: {body}\nSource: {href}")
#         else:
#             snippets.append(f"{title}: {body}")

#     return "\n\n".join(snippets).strip()


# # -------------------------------
# # 🧠 REWRITE
# # -------------------------------
# def rewrite_query(query, session_id):
#     logger.info(f"[Rewrite] Original: {query}")

#     memory = get_memory(session_id)
#     if not memory:
#         return query

#     history = "\n".join(
#         f"User: {m['user']}\nBot: {m['bot']}" for m in memory
#     )

#     prompt = f"""
# You are a query rewriting assistant.

# Your task:
# Convert the user's question into a clear, complete, standalone question.

# STRICT RULES:
# - Output ONLY one rewritten question
# - Do NOT explain anything
# - Do NOT return multiple versions
# - Do NOT add extra text
# - Resolve references like "him", "that", "it" using conversation
# - If already clear, return as is

# Conversation History:
# {history}

# User Query:
# {query}

# Final Rewritten Question:
# """

#     try:
#         res = llm.generate(prompt)
#         if not res:
#             return query
#         return res.strip()
#     except:
#         return query


# # -------------------------------
# # 🤖 GEMINI
# # -------------------------------
# def is_usable_ai_answer(answer):
#     if not answer:
#         return False

#     cleaned = answer.strip()
#     if len(cleaned) < 20:
#         return False

#     weak_signals = [
#         "not enough information",
#         "i don't have enough information",
#         "i do not have enough information",
#         "i'm not sure",
#         "i am not sure",
#         "i cannot answer",
#         "i can't answer",
#         "unable to answer",
#         "no reliable answer",
#         "not able to fetch",
#         "not available",
#         "not provided",
#         "unknown",
#         "NOT_ENOUGH_INFORMATION"
#     ]

#     lowered = cleaned.lower()
#     return not any(signal.lower() in lowered for signal in weak_signals)


# def ask_gemini(query, session_id, context=None):
#     logger.info("[Gemini] Call")

#     memory = get_memory(session_id)

#     history = "\n".join(
#         f"User: {m['user']}\nBot: {m['bot']}" for m in memory
#     )

#     if context and len(context.strip()) >= 20:
#         context_section = f"""
# Use the web context below only if it is relevant to the user's question.
# If the context is relevant, combine it with your own reasoning into one concise answer.

# Web Context:
# {context}
# """
#     else:
#         context_section = """
# No external context is available.
# Answer from your own knowledge only when you are confident.
# """

#     prompt = f"""
# You are Vero, an intelligent and concise AI assistant.

# INSTRUCTIONS:
# - Do NOT repeat the question
# - Be direct and helpful
# - If the answer requires current/live information that you cannot verify, say NOT_ENOUGH_INFORMATION
# - Do NOT hallucinate unknown facts
# - If unsure, say NOT_ENOUGH_INFORMATION
# - Do NOT add source tags

# Conversation History:
# {history}

# {context_section}

# User Question:
# {query}

# Final Answer:
# """

#     try:
#         res = llm.generate(prompt)
#         if not res:
#             return None
#         return res
#     except Exception as e:
#         logger.error(f"[Gemini ERROR] {str(e)}")

#         # return error info so caller knows why it failed
#         return f"[AI_ERROR] {str(e)}"


# # -------------------------------
# # 🚀 API
# # -------------------------------
# app = FastAPI()

# from fastapi.middleware.cors import CORSMiddleware

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# class ChatRequest(BaseModel):
#     query: str
#     session_id: str

# class LLMRequest(BaseModel):
#     prompt: str

# @app.post("/llm")
# async def llm_test(request: LLMRequest):
#     res = await asyncio.to_thread(llm.generate, request.prompt)
#     return {"response": res}


# @app.post("/chat")
# async def chat(request: ChatRequest):
#     request_id = str(uuid.uuid4())
#     start_time = time.time()

#     try:
#         q = request.query
#         sid = request.session_id

#         logger.info(f"[API] Incoming query: {q}")
#         log_event("request_received", request_id, query=q)

#         # REWRITE
#         query = await asyncio.to_thread(rewrite_query, q, sid)
#         log_event("query_rewritten", request_id, rewritten_query=query)

#         # CACHE
#         cached = get_cache(query)
#         if cached:
#             log_event("cache_hit", request_id)
#             logger.info(f"[API] Source: {cached['source']} | Confidence: {cached['confidence']}")
#             return cached

#         log_event("cache_miss", request_id)

#         final = None
#         source = "none"
#         confidence = 0.0
#         ai_error = None
#         ai_success = False
#         web_ai_success = False
#         has_web = False
#         excel_found = False

#         # AI FIRST
#         ai_answer = await asyncio.to_thread(ask_gemini, query, sid)

#         if ai_answer and "[AI_ERROR]" in ai_answer:
#             ai_error = ai_answer.replace("[AI_ERROR]", "").strip()
#             ai_answer = None

#         ai_success = is_usable_ai_answer(ai_answer)

#         log_event(
#             "ai_response",
#             request_id,
#             start_time=start_time,
#             ai_success=ai_success,
#             ai_error=ai_error
#         )

#         if ai_success:
#             final = ai_answer.strip()
#             source = "ai"
#             confidence = 0.7

#         # WEB SECOND
#         if not final:
#             web_results = await asyncio.to_thread(search_web, query)
#             has_web = bool(web_results)
#             web_context = build_web_context(web_results)

#             log_event(
#                 "web_used",
#                 request_id,
#                 start_time=start_time,
#                 has_web=has_web,
#                 web_results=len(web_results) if web_results else 0
#             )

#             if has_web and web_context:
#                 web_ai_answer = await asyncio.to_thread(ask_gemini, query, sid, web_context)

#                 if web_ai_answer and "[AI_ERROR]" in web_ai_answer:
#                     ai_error = web_ai_answer.replace("[AI_ERROR]", "").strip()
#                     web_ai_answer = None

#                 web_ai_success = is_usable_ai_answer(web_ai_answer)

#                 log_event(
#                     "web_ai_response",
#                     request_id,
#                     start_time=start_time,
#                     web_ai_success=web_ai_success,
#                     ai_error=ai_error
#                 )

#                 if web_ai_success:
#                     final = web_ai_answer.strip()
#                     source = "internet+ai"
#                     confidence = 0.75
#                 else:
#                     final = format_web_fallback(web_results)
#                     if final:
#                         source = "internet"
#                         confidence = 0.55

#         # EXCEL LAST
#         if not final:
#             results = await asyncio.to_thread(find_top_k, query)
#             context, conf, results = await asyncio.to_thread(build_context, results)
#             excel_found = bool(context)

#             log_event(
#                 "retrieval_result",
#                 request_id,
#                 start_time=start_time,
#                 context_found=excel_found,
#                 confidence=conf
#             )

#             if excel_found:
#                 final = context
#                 source = "excel"
#                 confidence = conf

#         if not final:
#             final = "No reliable answer found."
#             source = "none"
#             confidence = 0.0

#         log_event(
#             "source_decision",
#             request_id,
#             start_time=start_time,
#             ai_success=ai_success,
#             has_web=has_web,
#             web_ai_success=web_ai_success,
#             excel_found=excel_found,
#             final_source=source
#         )

#         # MEMORY
#         await asyncio.to_thread(update_memory, sid, q, final)

#         logger.info(f"[API] Source: {source} | Confidence: {confidence}")

#         response = {
#             "answer": final,
#             "source": source,
#             "confidence": confidence
#         }

#         set_cache(query, response)

#         log_event(
#             "response_sent",
#             request_id,
#             start_time=start_time,
#             source=source,
#             confidence=confidence,
#             answer_length=len(final)
#         )

#         return response

#     except Exception as e:
#         logger.error(f"[API ERROR] {e}")
#         log_event("error", request_id, error=str(e))
#         return {"error": "Internal server error"}


from fastapi import FastAPI
from pydantic import BaseModel
from ddgs import DDGS
import google.generativeai as genai
import time
import logging
from dotenv import load_dotenv
import os
import numpy as np
import asyncio
import uuid
import json
import sqlite3
import faiss

from rapidfuzz import fuzz
from sentence_transformers import SentenceTransformer

if os.getenv("DEBUG"):
    print("APP DB PATH:", os.path.abspath("chatbot.db"))




# -------------------------------
# 🧠 MEMORY STORE
# -------------------------------
memory_store = {}

def get_memory(session_id):
    return memory_store.get(session_id, [])

def update_memory(session_id, user, bot):
    memory_store.setdefault(session_id, [])
    memory_store[session_id].append({"user": user, "bot": bot})
    memory_store[session_id] = memory_store[session_id][-3:]


# -------------------------------
# ⚡ CACHE
# -------------------------------
response_cache = {}
CACHE_TTL = 600

def get_cache(key):
    entry = response_cache.get(key)
    if not entry:
        return None

    value, ts = entry
    if time.time() - ts > CACHE_TTL:
        logger.info(f"[CACHE] Expired: {key}")
        del response_cache[key]
        return None

    logger.info(f"[CACHE] HIT: {key}")
    return value

def set_cache(key, value):
    response_cache[key] = (value, time.time())
    logger.info(f"[CACHE] STORED: {key}")


# -------------------------------
# 🧾 LOGGING
# -------------------------------
logger = logging.getLogger("chatbot")
logger.setLevel(logging.DEBUG)

formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

file_handler = logging.FileHandler("chatbot.log")
console_handler = logging.StreamHandler()

file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

logger.addHandler(file_handler)
logger.addHandler(console_handler)

def log_event(event, request_id, start_time=None, **kwargs):
    log_data = {
        "event": event,
        "request_id": request_id,
        **kwargs
    }

    if start_time is not None:
        log_data["time_ms"] = int((time.time() - start_time) * 1000)

    logger.info(json.dumps(log_data))


# -------------------------------
# 🔐 ENV
# -------------------------------
load_dotenv()
api_key = os.getenv("API_KEY")

if not api_key:
    logger.critical("API key missing")
    exit()

genai.configure(api_key=api_key)
model = genai.GenerativeModel("models/gemini-2.5-flash")

class LLMService:
    def __init__(self, model):
        self.model = model

    def generate(self, prompt: str):
        try:
            res = self.model.generate_content(prompt)
            return res.text if res and res.text else None
        except Exception as e:
            logger.error(f"[LLM ERROR] {e}")
            return None


# initialize once
llm = LLMService(model)



# -------------------------------
# 🔍 CLEAN
# -------------------------------
def clean_text(text):
    return " ".join(text.lower().strip().split())


# -------------------------------
# 🔥 EMBEDDINGS
# -------------------------------
embedder = SentenceTransformer("all-MiniLM-L6-v2")

last_loaded_time = 0
CACHE_REFRESH_INTERVAL = 300  # 5 minutes


def load_data():
    conn = sqlite3.connect("chatbot.db")
    cursor = conn.cursor()

    cursor.execute("SELECT id, question, answer, embedding FROM qa")
    rows = cursor.fetchall()

    conn.close()

    questions = []
    answers = []
    embeddings = []

    for row in rows:
        q = row[1]
        a = row[2]
        emb = row[3]
        questions.append(clean_text(q))
        answers.append(a)
        embeddings.append(np.array(json.loads(emb)))

    return questions, answers, embeddings

def build_faiss_index(embeddings):
    dim = len(embeddings[0])
    index = faiss.IndexFlatL2(dim)


    vectors = np.array(embeddings).astype("float32")
    index.add(vectors)

    return index

questions, answers, question_embeddings = load_data()
faiss_index = build_faiss_index(question_embeddings)
last_loaded_time = time.time()


# -------------------------------
# REFRESH FUNCTION
# -------------------------------
def get_data():
    global questions, answers, question_embeddings, faiss_index, last_loaded_time

    if time.time() - last_loaded_time > CACHE_REFRESH_INTERVAL:
        logger.info("[DB] Refreshing embeddings + FAISS index")

        # ✅ FIRST load new data
        questions, answers, question_embeddings = load_data()

        # ✅ THEN rebuild FAISS
        faiss_index = build_faiss_index(question_embeddings)

        last_loaded_time = time.time()

    return questions, answers, question_embeddings, faiss_index

faiss_index = build_faiss_index(question_embeddings)

# -------------------------------
# 🔥 HYBRID SCORE
# -------------------------------
def hybrid_score(query, question, query_emb, question_emb):
    fuzzy = fuzz.ratio(query, question) / 100
    semantic = np.dot(query_emb, question_emb) / (
        np.linalg.norm(query_emb) * np.linalg.norm(question_emb)
    )
    final = 0.7 * semantic + 0.3 * fuzzy
    return final, fuzzy, semantic


def compute_confidence(final, fuzzy, semantic):
    return float(max(0, min(1, 0.5*final + 0.25*fuzzy + 0.25*semantic)))


# -------------------------------
# 🔥 RETRIEVAL
# -------------------------------
def find_top_k(query, k=5):
    logger.info(f"[Top-K] Query: {query}")

    query = clean_text(query)
    q_emb = embedder.encode(query).astype("float32")

    questions, answers, question_embeddings, faiss_index = get_data()

    q_emb_2d = np.array([q_emb])

    distances, indices = faiss_index.search(q_emb_2d, k)

    scores = []

    for rank, idx in enumerate(indices[0]):
        question = questions[idx]
        answer = answers[idx]
        emb = question_embeddings[idx]

        dist = distances[0][rank]

        final, fuzzy, semantic = hybrid_score(query, question, q_emb, emb)

        final = 0.6 * semantic + 0.2 * fuzzy + 0.2 * (1 / (1 + dist))

        logger.debug(
            f"{question} → final:{final} | dist:{dist} | fuzzy:{fuzzy} | semantic:{semantic}"
        )

        scores.append((final, fuzzy, semantic, answer))

    scores.sort(reverse=True, key=lambda x: x[0])
    return scores[:k]


def build_context(results):
    logger.info("[Context] Building")

    context = ""
    max_conf = 0

    for final, fuzzy, semantic, ans in results:
        if final > 0.25 or fuzzy > 0.45 or semantic > 0.4:
            context += f"- {ans}\n"

            conf = compute_confidence(final, fuzzy, semantic)
            max_conf = max(max_conf, conf)

            logger.debug(
                f"[SELECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic} | conf:{conf}"
            )
        else:
            logger.debug(
                f"[REJECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
            )

    if not context:
        logger.warning("[Context] Empty")

    return context.strip(), max_conf, results



# -------------------------------
# 🌐 WEB
# -------------------------------
def search_web(query):
    logger.info(f"[Web] Query: {query}")

    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5))

        cleaned = []
        for result in results:
            body = result.get("body", "").strip()
            if not body or len(body) > 500:
                continue

            cleaned.append({
                "title": result.get("title", "").strip(),
                "href": result.get("href", "").strip(),
                "body": body
            })

        return cleaned[:3]

    except Exception as e:
        logger.error(f"[Web] {e}")
        return []


def build_web_context(results):
    if not results:
        return ""

    context = ""
    for i, result in enumerate(results, start=1):
        title = result.get("title") or "Untitled"
        body = result.get("body") or ""
        href = result.get("href") or ""
        context += f"{i}. {title}\n{body}\nURL: {href}\n\n"

    return context.strip()


def format_web_fallback(results):
    snippets = []
    for result in results[:2]:
        title = result.get("title") or "Web result"
        body = result.get("body") or ""
        href = result.get("href") or ""

        if href:
            snippets.append(f"{title}: {body}\nSource: {href}")
        else:
            snippets.append(f"{title}: {body}")

    return "\n\n".join(snippets).strip()


# -------------------------------
# 🧠 REWRITE
# -------------------------------
def rewrite_query(query, session_id):
    logger.info(f"[Rewrite] Original: {query}")

    memory = get_memory(session_id)
    if not memory:
        return query

    history = "\n".join(
        f"User: {m['user']}\nBot: {m['bot']}" for m in memory
    )

    prompt = f"""
You are a query rewriting assistant.

Your task:
Convert the user's question into a clear, complete, standalone question.

STRICT RULES:
- Output ONLY one rewritten question
- Do NOT explain anything
- Do NOT return multiple versions
- Do NOT add extra text
- Resolve references like "him", "that", "it" using conversation
- If already clear, return as is

Conversation History:
{history}

User Query:
{query}

Final Rewritten Question:
"""

    try:
        res = llm.generate(prompt)
        if not res:
            return query
        return res.strip()
    except:
        return query


# -------------------------------
# 🤖 GEMINI
# -------------------------------
def is_usable_ai_answer(answer):
    if not answer:
        return False

    cleaned = answer.strip()
    if len(cleaned) < 20:
        return False

    weak_signals = [
        "not enough information",
        "i don't have enough information",
        "i do not have enough information",
        "i'm not sure",
        "i am not sure",
        "i cannot answer",
        "i can't answer",
        "unable to answer",
        "no reliable answer",
        "not able to fetch",
        "not available",
        "not provided",
        "unknown",
        "NOT_ENOUGH_INFORMATION"
    ]

    lowered = cleaned.lower()
    return not any(signal.lower() in lowered for signal in weak_signals)


def ask_gemini(query, session_id, context=None, context_label="Context"):
    logger.info("[Gemini] Call")

    memory = get_memory(session_id)

    history = "\n".join(
        f"User: {m['user']}\nBot: {m['bot']}" for m in memory
    )

    if context and len(context.strip()) >= 20:
        context_section = f"""
The following background information has been retrieved to help you answer.
Use it as factual grounding — but respond naturally and conversationally as if you already know this.
Do NOT copy, quote, or bullet-point the context. Do NOT say "according to the context" or similar.
Just answer the user's question directly in a helpful, human tone.

Background Information:
{context}
"""
    else:
        context_section = """
No background information is available.
Answer from your own knowledge only when you are confident.
If you are not confident, say NOT_ENOUGH_INFORMATION.
"""

    prompt = f"""
You are Vero, a helpful and conversational AI assistant.

STRICT RULES:
- Answer the user's question directly and naturally — like a knowledgeable human would
- Do NOT repeat, copy, or rephrase the background information verbatim
- Do NOT say "based on the context", "according to the information", or anything similar
- Do NOT use bullet points unless the answer genuinely requires a list
- Do NOT repeat the question
- Keep the answer concise and on-point
- If you cannot give a reliable answer, say NOT_ENOUGH_INFORMATION

Conversation History:
{history}

{context_section}

User Question:
{query}

Answer:
"""

    try:
        res = llm.generate(prompt)
        if not res:
            return None
        return res
    except Exception as e:
        logger.error(f"[Gemini ERROR] {str(e)}")
        return f"[AI_ERROR] {str(e)}"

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


def ai_confidence(answer: str):
    if not answer:
        return 0.0

    length = len(answer.strip())

    if length < 20:
        return 0.3
    elif length < 60:
        return 0.5
    elif length < 150:
        return 0.7
    else:
        return 0.85


def web_confidence(web_results):
    if not web_results:
        return 0.0

    count = len(web_results)

    if count == 1:
        return 0.4
    elif count == 2:
        return 0.5
    else:
        return 0.6


def hybrid_confidence(ai_ans, web_results):
    ai_c = ai_confidence(ai_ans)
    web_c = web_confidence(web_results)

    return round(0.7 * ai_c + 0.3 * web_c, 2)


@app.post("/chat")
async def chat(request: ChatRequest):
    request_id = str(uuid.uuid4())
    start_time = time.time()

    try:
        q = request.query
        sid = request.session_id

        logger.info(f"[API] Incoming query: {q}")
        log_event("request_received", request_id, query=q)

        # REWRITE
        query = await asyncio.to_thread(rewrite_query, q, sid)
        log_event("query_rewritten", request_id, rewritten_query=query)

        # CACHE
        cached = get_cache(query)
        if cached:
            log_event("cache_hit", request_id)
            logger.info(f"[API] Source: {cached['source']} | Confidence: {cached['confidence']}")
            return cached

        log_event("cache_miss", request_id)

        final = None
        source = "none"
        confidence = 0.0
        ai_error = None
        ai_success = False
        web_ai_success = False
        has_web = False
        excel_found = False

        # ── STEP 1: Retrieve from Excel/DB ──────────────────────────────────
        results = await asyncio.to_thread(find_top_k, query)
        context, conf, results = await asyncio.to_thread(build_context, results)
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
            ai_answer = await asyncio.to_thread(
                ask_gemini,
                query,
                sid,
                context,
                "excel context"
            )

            if ai_answer and "[AI_ERROR]" in ai_answer:
                ai_error = ai_answer.replace("[AI_ERROR]", "").strip()
                ai_answer = None

            ai_success = is_usable_ai_answer(ai_answer)

            if excel_found and not ai_success:

                top_answer = results[0][3] if results else context

                final = f"{top_answer}"
                source = "excel"
                confidence = conf

            log_event(
                "ai_response",
                request_id,
                start_time=start_time,
                ai_success=ai_success,
                ai_error=ai_error
            )

            if ai_success:
                final = ai_answer.strip()

                used_excel = False

                if context:
                    try:
                        context_emb = embedder.encode(context).astype("float32")
                        answer_emb = embedder.encode(final).astype("float32")

                        sim = np.dot(answer_emb, context_emb) / (
                            np.linalg.norm(answer_emb) * np.linalg.norm(context_emb)
                        )

                        if sim > 0.5:
                            used_excel = True

                    except Exception as e:
                        logger.error(f"[SIM ERROR] {e}")

                if used_excel:
                    source = "excel+ai"
                    confidence = conf
                else:
                    source = "ai"
                    confidence = ai_confidence(final)

        # ── STEP 3: No Excel context (or AI rejected it) → call AI directly ─
        if not final:
            ai_answer = await asyncio.to_thread(ask_gemini, query, sid)

            if ai_answer and "[AI_ERROR]" in ai_answer:
                ai_error = ai_answer.replace("[AI_ERROR]", "").strip()
                ai_answer = None

            ai_success = is_usable_ai_answer(ai_answer)

            log_event(
                "ai_response",
                request_id,
                start_time=start_time,
                ai_success=ai_success,
                ai_error=ai_error
            )

            if ai_success:
                final = ai_answer.strip()
                source = "ai"
                confidence = ai_confidence(final)

        # ── STEP 4: AI failed → search web, pass to AI ──────────────────────
        if not final:
            web_results = await asyncio.to_thread(search_web, query)
            has_web = bool(web_results)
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

                if web_ai_answer and "[AI_ERROR]" in web_ai_answer:
                    ai_error = web_ai_answer.replace("[AI_ERROR]", "").strip()
                    web_ai_answer = None

                web_ai_success = is_usable_ai_answer(web_ai_answer)

                log_event(
                    "web_ai_response",
                    request_id,
                    start_time=start_time,
                    web_ai_success=web_ai_success,
                    ai_error=ai_error
                )

                if web_ai_success:
                    final = web_ai_answer.strip()

                    used_web = False

                    if web_context:
                        try:
                            context_emb = embedder.encode(web_context).astype("float32")
                            answer_emb = embedder.encode(final).astype("float32")

                            sim = np.dot(answer_emb, context_emb) / (
                                np.linalg.norm(answer_emb) * np.linalg.norm(context_emb)
                            )

                            if sim > 0.5:
                                used_web = True

                        except Exception as e:
                            logger.error(f"[SIM ERROR] {e}")

                    if used_web:
                        source = "internet+ai"
                        confidence = hybrid_confidence(final, web_results)
                    else:
                        source = "ai"
                        confidence = ai_confidence(final)

            # ── STEP 5: AI+web failed → return raw web snippets ─────────────
            if not final and has_web:
                final = format_web_fallback(web_results)
                if final:
                    source = "internet"
                    confidence = web_confidence(web_results)

        # ── STEP 6: Everything failed ────────────────────────────────────────
        if not final:
            final = "No reliable answer found."
            source = "none"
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
            "answer": final,
            "source": source,
            "confidence": confidence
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
        return {"error": "Internal server error"}
    



####################################################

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
from services.llm import ask_gemini, is_usable_ai_answer, llm,rewrite_query, stream_response, verify_answer

#web search
from services.web import search_web, build_web_context, format_web_fallback

##retrieval
from services.retrieval import find_top_k, build_context, refresh_data



#confidence
from utils.confidence import ai_confidence, web_confidence, hybrid_confidence

if os.getenv("DEBUG"):
    print("APP DB PATH:", os.path.abspath("chatbot.db"))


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

    response = await chat(request)  # reuse your logic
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
        q = request.query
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
            return cached

        log_event("cache_miss", request_id)

        final = None
        source = "none"
        confidence = 0.0
        ai_error = None
        ai_success = False
        web_ai_success = False
        has_web = False
        excel_found = False

        # ── STEP 1: Retrieve from Excel/DB ──────────────────────────────────

        results = await asyncio.to_thread(find_top_k, query)
        context, conf, results = await asyncio.to_thread(build_context, results)

        top_answers = [r[4] for r in results[:5]]##new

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

            # 🔥 HIGH confidence → skip LLM (fastest)
            if conf > 0.9 and len(results[0][3]) > 30:
                ai_answer = results[0][3]

            # ⚡ MEDIUM confidence → ONLY 1 LLM call (re-ranking)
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

            # 🧠 LOW confidence → full context generation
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

                web_results = search_web(query)
                final = format_web_fallback(web_results)

                source = "internet"
                confidence = 0.5

                return {
                    "answer": final,
                    "source": source,
                    "confidence": confidence
                }

            if ai_answer and "[AI_ERROR]" in ai_answer:
                ai_error = ai_answer.replace("[AI_ERROR]", "").strip()
                ai_answer = None

            ai_success = is_usable_ai_answer(ai_answer)

            if ai_success and not verify_answer(query, ai_answer, context):
                logger.warning("⚠️ Answer failed verification")
                ai_success = False

            if excel_found and conf > 0.6 and not ai_success:

                top_answer = results[0][3] if results else context

                final = f"{top_answer}"
                source = "excel"
                confidence = conf

            log_event(
                "ai_response",
                request_id,
                start_time=start_time,
                ai_success=ai_success,
                ai_error=ai_error
            )

            if ai_success:
                final = ai_answer.strip()

                source = "excel+ai"
                confidence = conf

        # ── STEP 3: No Excel context (or AI rejected it) → call AI directly ─
        if not final:
            ai_answer = await asyncio.to_thread(ask_gemini, query, sid)

            if ai_answer == "LLM_UNAVAILABLE":
                logger.warning("⚠️ LLM unavailable (direct AI), switching to web")

                web_results = await asyncio.to_thread(search_web, query)
                final = format_web_fallback(web_results)

                return {
                    "answer": final,
                    "source": "internet",
                    "confidence": 0.5
                }

            if ai_answer and "[AI_ERROR]" in ai_answer:
                ai_error = ai_answer.replace("[AI_ERROR]", "").strip()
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
                final = ai_answer.strip()
                source = "ai"
                confidence = ai_confidence(final)

        # ── STEP 4: AI failed → search web, pass to AI ──────────────────────
        if not final:
            web_results = await asyncio.to_thread(search_web, query)
            has_web = bool(web_results)
            web_context = build_web_context(web_results)

            log_event(
                "web_used",
                request_id,
                start_time=start_time,
                has_web=has_web,
                web_results=len(web_results) if web_results else 0
            )

            if has_web and web_context:
                if web_ai_answer == "LLM_UNAVAILABLE":
                    logger.warning("⚠️ LLM unavailable during web AI")

                    final = format_web_fallback(web_results)
                    source = "internet"
                    confidence = web_confidence(web_results)

                    return {
                        "answer": final,
                        "source": source,
                        "confidence": confidence
                    }

                if web_ai_answer and "[AI_ERROR]" in web_ai_answer:
                    ai_error = web_ai_answer.replace("[AI_ERROR]", "").strip()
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
                    final = web_ai_answer.strip()

                    source = "internet+ai"
                    confidence = hybrid_confidence(final, web_results)

            # ── STEP 5: AI+web failed → return raw web snippets ─────────────
            if not final and has_web:
                final = format_web_fallback(web_results)
                if final:
                    source = "internet"
                    confidence = web_confidence(web_results)

        # ── STEP 6: Everything failed ────────────────────────────────────────
        if not final:
            final = "No reliable answer found."
            source = "none"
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
            "answer": final,
            "source": source,
            "confidence": confidence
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
        return {"error": "Internal server error"}