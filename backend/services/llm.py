from dotenv import load_dotenv
import os
import google.generativeai as genai
from utils.logger import logger
from services.memory import get_memory
import asyncio

#API KEY
load_dotenv()
api_key = os.getenv("API_KEY")

if not api_key:
    logger.critical("API key missing")
    exit()

genai.configure(api_key=api_key)
model = genai.GenerativeModel("models/gemini-2.5-flash")

#LLM SERVICE
class LLMService:
    def __init__(self, model):
        self.model = model

    def generate(self, prompt: str):
        try:
            res = self.model.generate_content(
            prompt,
            generation_config={
                "max_output_tokens": 400,   # 🔥 controls length
                "temperature": 0.4          # keeps answers focused
            }
        )
            return res.text if res and res.text else None
        
        except Exception as e:
            logger.error(f"[LLM ERROR] {e}")

            # 🔥 Detect quota issues
            if "quota" in str(e).lower() or "limit" in str(e).lower():
                return "LLM_UNAVAILABLE"

            return None
        
async def stream_response(text: str):
    words = text.split()

    chunk = ""
    for i, word in enumerate(words):
        chunk += word + " "

        # send every ~5 words
        if i % 5 == 0:
            yield chunk.strip()
            await asyncio.sleep(0.05)

    if chunk:
        yield chunk.strip()


# initialize once
llm = LLMService(model)


# -------------------------------
# 🤖 GEMINI
# -------------------------------
def is_usable_ai_answer(answer):
    if not answer:
        return False

    cleaned = answer.strip()
    lowered = cleaned.lower()

    # ❌ Too short
    if len(cleaned) < 20:
        return False

    # ❌ Weak / useless answers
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

    if any(signal in lowered for signal in weak_signals):
        return False

    # 🔥 Light sanity check (not aggressive)
    # Reject answers that are just 1 repeated word
    words = cleaned.split()
    if len(words) > 5 and len(set(words)) == 1:
        return False

    return True


def ask_gemini(query, session_id, context=None, context_label="Context"):
    logger.info("[Gemini] Call")

    memory = get_memory(session_id)

    history = "\n".join(
        f"User: {m['user']}\nBot: {m['bot']}" for m in memory
    )

    if context and len(context.strip()) >= 20:
        context_section = f"""
The following background information is provided to help answer the question.

IMPORTANT:
- Use ONLY the most relevant parts
- DO NOT include unnecessary details
- Summarize aggressively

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

SSTRICT RULES:
- Answer the user's question clearly and directly
- Focus on the MAIN topic of the question
- Do NOT drift to related people or entities unless necessary
- Keep the answer concise but complete
- Avoid unnecessary details, but do not omit key information
- Prefer 4–6 sentences if needed for clarity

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



def verify_answer(query, answer, context=None):
    if not answer:
        return False

    query_words = set(query.lower().split())
    answer_words = set(answer.lower().split())

    overlap = len(query_words & answer_words)

    # 🔥 If almost no overlap → suspicious
    if overlap < 2:
        return False

    # 🔥 If context exists → check alignment
    if context:
        context_words = set(context.lower().split())
        context_overlap = len(answer_words & context_words)

        if context_overlap < 3:
            return False

    return True