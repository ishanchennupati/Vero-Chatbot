###WITH ONLY EXCEL

# import pandas as pd

# # Load Excel
# df = pd.read_excel("data.xlsx")

# # Function to find answer
# def find_answer(query):
#     query = query.lower()

#     for _, row in df.iterrows():
#         if query in row['question'].lower():
#             return row['answer']

#     return "Not found"

# # Chat loop
# while True:
#     user_input = input("Ask: ")
#     response = find_answer(user_input)
#     print("Bot:", response)

### WITH INTERNET,EXCEL

# import pandas as pd
# import time
# from difflib import SequenceMatcher
# from ddgs import DDGS

# # 📊 Load Excel
# df = pd.read_excel("data.xlsx")

# # -------------------------------
# # 🔍 Similarity Function
# # -------------------------------
# def similarity(a, b):
#     return SequenceMatcher(None, a, b).ratio()

# # -------------------------------
# # 📊 Find Answer from Excel
# # -------------------------------
# def find_answer(query):
#     query = query.lower()
#     best_match = None
#     highest_score = 0

#     for _, row in df.iterrows():
#         question = str(row['question']).lower()
#         score = similarity(query, question)

#         if score > highest_score:
#             highest_score = score
#             best_match = row['answer']

#     if highest_score > 0.5:
#         return best_match

#     return "Not found"

# # -------------------------------
# # 🌐 Search Internet (FREE)
# # -------------------------------
# def search_web(query):
#     time.sleep(1)

#     for _ in range(3):
#         try:
#             with DDGS() as ddgs:
#                 results = list(ddgs.text(query, max_results=3))

#             if results:
#                 return "\n".join([r['body'] for r in results])

#         except:
#             continue

#     return "Sorry, no information found online."

# # -------------------------------
# # 💬 MAIN LOOP
# # -------------------------------
# while True:
#     user_input = input("Ask: ")

#     # Step 1: Check Excel
#     answer = find_answer(user_input)

#     if answer != "Not found":
#         print("Bot:", answer)

#     else:
#         print("Bot: Searching internet...")

#         # Step 2: Search Web
#         web_answer = search_web(user_input)

#         print("Bot:", web_answer)

### 3)WITH INTERNET,EXCEL,LLM

# import pandas as pd
# from difflib import SequenceMatcher
# from ddgs import DDGS
# import google.generativeai as genai
# import time

# # 🔑 Configure Gemini
# genai.configure(api_key="AIzaSyB9bGVpLahZb1DdBENhNIXsyxumkBBrk2w")

# model = genai.GenerativeModel("models/gemini-2.5-flash")

# # 📊 Load Excel
# df = pd.read_excel("data.xlsx")

# # -------------------------------
# # 🔍 Similarity Function
# # -------------------------------
# def similarity(a, b):
#     return SequenceMatcher(None, a, b).ratio()

# # -------------------------------
# # 📊 Find Answer from Excel
# # -------------------------------
# def find_answer(query):
#     query = query.lower()
#     best_match = None
#     highest_score = 0

#     for _, row in df.iterrows():
#         question = str(row['question']).lower()
#         score = similarity(query, question)

#         if score > highest_score:
#             highest_score = score
#             best_match = row['answer']

#     if highest_score > 0.5:
#         return best_match

#     return "Not found"

# # -------------------------------
# # 🌐 Search Internet
# # -------------------------------
# def search_web(query):
#     time.sleep(1)  # avoid rate limit

#     try:
#         with DDGS() as ddgs:
#             results = list(ddgs.text(query, max_results=3))

#         if results:
#             return " ".join([r['body'] for r in results])
#     except:
#         pass

#     return "No reliable information found online."

# # -------------------------------
# # 🤖 Gemini Response
# # -------------------------------
# def ask_gemini(query, context):
#     prompt = f"""
#     You are a helpful customer support assistant.

#     Use the context below to answer clearly and politely.

#     Context:
#     {context}

#     Question:
#     {query}

#     If unsure, say you don't know.
#     """

#     response = model.generate_content(prompt)
#     return response.text

# # -------------------------------
# # 💬 MAIN LOOP
# # -------------------------------
# while True:
#     user_input = input("Ask: ")

#     # Step 1: Excel
#     answer = find_answer(user_input)

#     if answer != "Not found":
#         print("Bot:", answer)

#     else:
#         print("Bot: Searching internet...")

#         # Step 2: Web
#         web_data = search_web(user_input)

#         # Step 3: Gemini
#         final_answer = ask_gemini(user_input, web_data)

#         print("Bot:", final_answer)


#with internet,excel,llm + logging setup

# import pandas as pd
# from difflib import SequenceMatcher
# from ddgs import DDGS
# import google.generativeai as genai
# import time
# import logging

# # ✅ NEW (for API masking)
# from dotenv import load_dotenv
# import os

# # -------------------------------
# # 🧾 LOGGING SETUP
# # -------------------------------
# logging.basicConfig(
#     level=logging.INFO,
#     format="%(asctime)s - %(levelname)s - %(message)s",
#     handlers=[
#         logging.FileHandler("chatbot.log"),
#         logging.StreamHandler()
#     ]
# )

# # -------------------------------
# # 🔐 Load API Key Securely
# # -------------------------------
# load_dotenv()

# api_key = os.getenv("API_KEY")

# if not api_key:
#     logging.critical("API key not found! Please add it to .env file.")
#     exit()

# # -------------------------------
# # 🔑 Configure Gemini
# # -------------------------------
# genai.configure(api_key=api_key)
# model = genai.GenerativeModel("models/gemini-2.0-flash")

# # -------------------------------
# # 📊 Load Excel
# # -------------------------------
# try:
#     df = pd.read_excel("data.xlsx")
#     logging.info("Excel loaded successfully")
# except Exception as e:
#     logging.error(f"Failed to load Excel: {e}")
#     exit()

# # -------------------------------
# # 🔍 Similarity Function
# # -------------------------------
# def similarity(a, b):
#     return SequenceMatcher(None, a, b).ratio()

# # -------------------------------
# # 📊 Find Answer from Excel
# # -------------------------------
# def find_answer(query):
#     logging.info(f"Searching Excel for: {query}")

#     query = query.lower()
#     best_match = None
#     highest_score = 0

#     for _, row in df.iterrows():
#         question = str(row['question']).lower()
#         score = similarity(query, question)

#         logging.debug(f"Comparing with: {question} | Score: {score}")

#         if score > highest_score:
#             highest_score = score
#             best_match = row['answer']

#     if highest_score > 0.5:
#         logging.info(f"Excel match found (score: {highest_score})")
#         return best_match

#     logging.warning("No match found in Excel")
#     return "Not found"

# # -------------------------------
# # 🌐 Search Internet
# # -------------------------------
# def search_web(query):
#     logging.info(f"Searching web for: {query}")

#     time.sleep(1)

#     try:
#         with DDGS() as ddgs:
#             results = list(ddgs.text(query, max_results=3))

#         if results:
#             logging.info(f"Web results fetched: {len(results)}")

#             cleaned = []
#             for r in results:
#                 text = r['body'].strip()

#                 if len(text) < 300:
#                     cleaned.append(text)

#             return "\n".join(cleaned[:2])

#     except Exception as e:
#         logging.error(f"Web search failed: {e}")

#     return "No reliable information found online."

# # -------------------------------
# # 🤖 Gemini Response
# # -------------------------------
# def ask_gemini(query, context):
#     logging.info("Sending request to Gemini")

#     prompt = f"""
#     You are a helpful customer support assistant.

#     Use the context below to answer clearly and politely.

#     Context:
#     {context}

#     Question:
#     {query}

#     If unsure, say you don't know.
#     """

#     try:
#         response = model.generate_content(prompt)
#         logging.info("Gemini response received")
#         return response.text

#     except Exception as e:
#         logging.error(f"Gemini failed: {e}")

#         return f"""
# Sorry, I'm unable to generate a refined answer right now.

# Here’s what I found online:

# {context}
# """

# # -------------------------------
# # 💬 MAIN LOOP
# # -------------------------------
# while True:
#     user_input = input("Ask: ")

#     logging.info(f"User input: {user_input}")

#     # Step 1: Excel
#     answer = find_answer(user_input)

#     if answer != "Not found":
#         logging.info("Response source: Excel")
#         print("Bot:", answer)

#     else:
#         logging.warning("Falling back to web + AI")
#         print("Bot: Searching internet...")

#         # Step 2: Web
#         web_data = search_web(user_input)

#         # Step 3: Gemini
#         final_answer = ask_gemini(user_input, web_data)

#         print("Bot:", final_answer)


## immplemented fast api here and used http method get


# from fastapi import FastAPI, Query
# import pandas as pd
# from difflib import SequenceMatcher
# from ddgs import DDGS
# import google.generativeai as genai
# import time
# import logging
# from dotenv import load_dotenv
# import os

# # -------------------------------
# # 🧾 ADVANCED LOGGING SETUP
# # -------------------------------
# logger = logging.getLogger("chatbot")
# logger.setLevel(logging.DEBUG)

# formatter = logging.Formatter(
#     "%(asctime)s - %(levelname)s - %(message)s"
# )

# file_handler = logging.FileHandler("chatbot.log")
# file_handler.setFormatter(formatter)

# console_handler = logging.StreamHandler()
# console_handler.setFormatter(formatter)

# logger.addHandler(file_handler)
# logger.addHandler(console_handler)

# # -------------------------------
# # 🔐 Load API Key
# # -------------------------------
# load_dotenv()
# api_key = os.getenv("API_KEY")

# if not api_key:
#     logger.critical("API key not found!")
#     exit()

# # -------------------------------
# # 🤖 Gemini Setup
# # -------------------------------
# genai.configure(api_key=api_key)
# model = genai.GenerativeModel("models/gemini-2.5-flash")

# # -------------------------------
# # 📊 Load Excel
# # -------------------------------
# try:
#     df = pd.read_excel("data.xlsx")
#     logger.info("Excel loaded successfully")
# except Exception as e:
#     logger.error(f"Excel load failed: {e}")
#     exit()

# # -------------------------------
# # 🔍 Similarity
# # -------------------------------
# def similarity(a, b):
#     return SequenceMatcher(None, a, b).ratio()

# # -------------------------------
# # 📊 Find Answer
# # -------------------------------
# def find_answer(query):
#     logger.info(f"Excel search: {query}")

#     query = query.lower()
#     best_match = None
#     highest_score = 0

#     for _, row in df.iterrows():
#         question = str(row['question']).lower()
#         score = similarity(query, question)

#         logger.debug(f"{question} → {score}")

#         if score > highest_score:
#             highest_score = score
#             best_match = row['answer']

#     if highest_score > 0.5:
#         logger.info(f"Excel hit ({highest_score})")
#         return best_match

#     logger.warning("No Excel match")
#     return None

# # -------------------------------
# # 🌐 Web Search
# # -------------------------------
# def search_web(query):
#     logger.info(f"Web search: {query}")
#     time.sleep(1)

#     try:
#         with DDGS() as ddgs:
#             results = list(ddgs.text(query, max_results=3))

#         cleaned = []
#         for r in results:
#             text = r['body'].strip()
#             if len(text) < 300:
#                 cleaned.append(text)

#         logger.info(f"Web results: {len(cleaned)}")
#         return "\n".join(cleaned[:2])

#     except Exception as e:
#         logger.error(f"Web search failed: {e}")
#         return "No data found"

# # -------------------------------
# # 🤖 Gemini
# # -------------------------------
# def ask_gemini(query, context):
#     logger.info("Gemini call")

#     prompt = f"""
#     You are a helpful customer support assistant.

#     Context:
#     {context}

#     Question:
#     {query}


#     If unsure, say you don't know.
#     """

#     try:
#         response = model.generate_content(prompt)
#         logger.info("Gemini success")
#         return response.text

#     except Exception as e:
#         logger.error(f"Gemini failed: {e}")
#         return f"AI unavailable.\n\n{context}"

# # -------------------------------
# # 🚀 FASTAPI APP
# # -------------------------------
# app = FastAPI()

# @app.get("/chat")
# def chat(query: str = Query(...)):
#     logger.info(f"User query: {query}")

#     if len(query) > 200:
#         return {"error": "Query too long"}

#     # Excel
#     answer = find_answer(query)

#     if answer:
#         logger.info("Source: Excel")
#         return {
#             "source": "excel",
#             "response": answer
#         }

#     # Web + AI
#     logger.warning("Fallback to web + AI")

#     web_data = search_web(query)
#     final_answer = ask_gemini(query, web_data)

#     return {
#         "source": "internet+ai",
#         "response": final_answer
#     }


## implemented rapid fuzz,post http method,top k retrieval,updated source response,input processing

# from fastapi import FastAPI
# from pydantic import BaseModel
# import pandas as pd
# from ddgs import DDGS
# import google.generativeai as genai
# import time
# import logging
# from dotenv import load_dotenv
# import os

# # 🔥 NEW: RapidFuzz import (REPLACES difflib)
# from rapidfuzz import fuzz


# # -------------------------------
# # 🧾 LOGGING SETUP
# # -------------------------------
# logger = logging.getLogger("chatbot")
# logger.setLevel(logging.DEBUG)

# formatter = logging.Formatter(
#     "%(asctime)s - %(levelname)s - %(message)s"
# )

# file_handler = logging.FileHandler("chatbot.log")
# file_handler.setFormatter(formatter)

# console_handler = logging.StreamHandler()
# console_handler.setFormatter(formatter)

# logger.addHandler(file_handler)
# logger.addHandler(console_handler)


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


# # -------------------------------
# # 📊 LOAD DATA
# # -------------------------------
# try:
#     df = pd.read_excel("data.xlsx")
#     logger.info("Excel loaded")
# except Exception as e:
#     logger.error(f"Excel load failed: {e}")
#     exit()


# # -------------------------------
# # 🔍 TEXT CLEANING
# # -------------------------------
# def clean_text(text):
#     return " ".join(text.lower().strip().split())


# # -------------------------------
# # 🔥 SIMILARITY (UPDATED ✅ RapidFuzz)
# # -------------------------------
# def similarity(a, b):
#     return fuzz.ratio(a, b) / 100  # normalize to 0–1


# # -------------------------------
# # 🔥 TOP-K RETRIEVAL
# # -------------------------------
# def find_top_k(query, k=3):
#     logger.info(f"[Top-K] Query: {query}")

#     query = clean_text(query)

#     scores = []

#     for _, row in df.iterrows():
#         question = clean_text(str(row['question']))
#         score = similarity(query, question)

#         logger.debug(f"{question} → {score}")
#         scores.append((score, row['answer']))

#     scores.sort(reverse=True, key=lambda x: x[0])
#     top_k = scores[:k]

#     logger.info(f"[Top-K] Scores: {[s[0] for s in top_k]}")

#     return top_k


# # -------------------------------
# # 🧠 CONTEXT BUILDER
# # -------------------------------
# def build_context(results):
#     logger.info("[Context] Building")

#     context = ""
#     max_score = 0

#     for score, answer in results:
#         if score > 0.6:  # threshold
#             context += f"- {answer}\n"
#             max_score = max(max_score, score)

#     if not context:
#         logger.warning("[Context] Empty")

#     return context.strip(), max_score


# # -------------------------------
# # 🌐 WEB SEARCH
# # -------------------------------
# def search_web(query):
#     logger.info(f"[Web] Query: {query}")
#     time.sleep(1)

#     try:
#         with DDGS() as ddgs:
#             results = list(ddgs.text(query, max_results=3))

#         cleaned = [r['body'] for r in results if len(r['body']) < 300]

#         logger.info(f"[Web] Results: {len(cleaned)}")

#         return "\n".join(cleaned[:2])

#     except Exception as e:
#         logger.error(f"[Web] Failed: {e}")
#         return "No data found"


# # -------------------------------
# # 🤖 GEMINI (WITH SOURCE FIX)
# # -------------------------------
# def ask_gemini(query, context):
#     logger.info("[Gemini] Call")

#     prompt = f"""
#     You are a helpful assistant.

#     Context:
#     {context}

#     Question:
#     {query}
#     """

#     try:
#         response = model.generate_content(prompt)

#         if not response.text:
#             logger.warning("[Gemini] Empty")
#             return context, "internet"

#         logger.info("[Gemini] Success")
#         return response.text, "ai"

#     except Exception as e:
#         logger.error(f"[Gemini] Failed: {e}")
#         return context, "internet"


# # -------------------------------
# # 🚀 FASTAPI
# # -------------------------------
# app = FastAPI()

# class ChatRequest(BaseModel):
#     query: str


# @app.post("/chat")
# def chat(request: ChatRequest):
#     query = request.query

#     logger.info(f"[API] Query: {query}")

#     if len(query) > 200:
#         return {"error": "Query too long"}

#     # -------------------------------
#     # 📊 STEP 1: Excel Top-K
#     # -------------------------------
#     top_k = find_top_k(query)
#     context, max_score = build_context(top_k)

#     if context and max_score > 0.6:
#         logger.info("[API] Source: Excel")

#         return {
#             "source": "excel",
#             "response": context
#         }

#     # -------------------------------
#     # 🌐 STEP 2: Web
#     # -------------------------------
#     logger.warning("[API] Falling back to web")

#     web_data = search_web(query)

#     # -------------------------------
#     # 🤖 STEP 3: Gemini
#     # -------------------------------
#     final, source = ask_gemini(query, web_data)

#     logger.info(f"[API] Source: {source}")

#     return {
#         "source": source,
#         "response": final
#     }

## added embeddings+rapidfuzz ,added structured output,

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

# # 🔥 Hybrid
# from rapidfuzz import fuzz
# from sentence_transformers import SentenceTransformer


# # -------------------------------
# # 🧾 LOGGING SETUP
# # -------------------------------
# logger = logging.getLogger("chatbot")
# logger.setLevel(logging.DEBUG)

# formatter = logging.Formatter(
#     "%(asctime)s - %(levelname)s - %(message)s"
# )

# file_handler = logging.FileHandler("chatbot.log")
# console_handler = logging.StreamHandler()

# file_handler.setFormatter(formatter)
# console_handler.setFormatter(formatter)

# file_handler.setLevel(logging.DEBUG)
# console_handler.setLevel(logging.DEBUG)

# logger.addHandler(file_handler)
# logger.addHandler(console_handler)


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


# # -------------------------------
# # 📊 LOAD DATA
# # -------------------------------
# try:
#     df = pd.read_excel("data.xlsx")
#     logger.info("Excel loaded")
# except Exception as e:
#     logger.error(f"Excel load failed: {e}")
#     exit()


# # -------------------------------
# # 🔍 TEXT CLEANING
# # -------------------------------
# def clean_text(text):
#     return " ".join(text.lower().strip().split())


# # -------------------------------
# # 🔥 LOAD EMBEDDINGS
# # -------------------------------
# embedder = SentenceTransformer("all-MiniLM-L6-v2")

# logger.info("Precomputing embeddings...")

# questions = [clean_text(str(q)) for q in df['question']]
# question_embeddings = embedder.encode(questions)

# logger.info("Embeddings ready")


# # -------------------------------
# # 🔥 HYBRID SCORE
# # -------------------------------
# def hybrid_score(query, question, query_emb, question_emb):
#     fuzzy_score = fuzz.ratio(query, question) / 100

#     semantic_score = np.dot(query_emb, question_emb) / (
#         np.linalg.norm(query_emb) * np.linalg.norm(question_emb)
#     )

#     final_score = 0.5 * fuzzy_score + 0.5 * semantic_score

#     return final_score, fuzzy_score, semantic_score


# # -------------------------------
# # 🔥 TOP-K RETRIEVAL
# # -------------------------------
# def find_top_k(query, k=3):
#     logger.info(f"[Top-K Hybrid] Query: {query}")

#     query = clean_text(query)
#     query_emb = embedder.encode(query)

#     scores = []

#     for i, q_emb in enumerate(question_embeddings):
#         question = questions[i]

#         final, fuzzy, semantic = hybrid_score(
#             query, question, query_emb, q_emb
#         )

#         logger.debug(
#             f"{question} → final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
#         )

#         scores.append((final, fuzzy, semantic, df.iloc[i]['answer']))

#     scores.sort(reverse=True, key=lambda x: x[0])
#     top_k = scores[:k]

#     logger.info(f"[Top-K Hybrid] Scores: {[s[0] for s in top_k]}")

#     return top_k


# # -------------------------------
# # 🧠 CONTEXT BUILDER (UPDATED RETURN ONLY)
# # -------------------------------
# def build_context(results):
#     logger.info("[Context] Building")

#     context = ""
#     max_score = 0

#     for final, fuzzy, semantic, answer in results:

#         if final > 0.5 or fuzzy > 0.75 or semantic > 0.65:
#             context += f"- {answer}\n"
#             max_score = max(max_score, final)

#             logger.debug(
#                 f"[SELECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
#             )
#         else:
#             logger.debug(
#                 f"[REJECTED] final:{final} | fuzzy:{fuzzy} | semantic:{semantic}"
#             )

#     if not context:
#         logger.warning("[Context] Empty")

#     # 🔥 ONLY CHANGE: added results
#     return context.strip(), max_score, results


# # -------------------------------
# # 🌐 WEB SEARCH
# # -------------------------------
# def search_web(query):
#     logger.info(f"[Web] Query: {query}")
#     time.sleep(1)

#     try:
#         with DDGS() as ddgs:
#             results = list(ddgs.text(query, max_results=3))

#         cleaned = [r['body'] for r in results if len(r['body']) < 300]

#         logger.info(f"[Web] Results: {len(cleaned)}")

#         return "\n".join(cleaned[:2])

#     except Exception as e:
#         logger.error(f"[Web] Failed: {e}")
#         return "No data found"


# # -------------------------------
# # 🤖 GEMINI
# # -------------------------------
# def ask_gemini(query, context):
#     logger.info("[Gemini] Call")

#     prompt = f"""
#     You are a helpful assistant.

#     Context:
#     {context}

#     Question:
#     {query}
#     """

#     try:
#         response = model.generate_content(prompt)

#         if not response.text:
#             logger.warning("[Gemini] Empty")
#             return context, "internet"

#         logger.info("[Gemini] Success")
#         return response.text, "ai"

#     except Exception as e:
#         logger.error(f"[Gemini] Failed: {e}")
#         return context, "internet"


# # -------------------------------
# # 🚀 FASTAPI
# # -------------------------------
# app = FastAPI()

# class ChatRequest(BaseModel):
#     query: str


# @app.post("/chat")
# def chat(request: ChatRequest):
#     query = request.query

#     logger.info(f"[API] Query: {query}")

#     if len(query) > 200:
#         return {"error": "Query too long"}

#     # -------------------------------
#     # 📊 STEP 1: Hybrid Retrieval
#     # -------------------------------
#     top_k = find_top_k(query)
#     context, max_score, results = build_context(top_k)

#     if context:
#         logger.info("[API] Source: Excel")

#         # 🔥 STRUCTURED OUTPUT
#         top_debug = [
#             {
#                 "final": float(r[0]),
#                 "fuzzy": float(r[1]),
#                 "semantic": float(r[2])
#             }
#             for r in results[:3]
#         ]

#         return {
#             "answer": context,
#             "source": "excel",
#             "confidence": float(max_score),
#             "debug": top_debug
#         }

#     # -------------------------------
#     # 🌐 STEP 2: Web
#     # -------------------------------
#     logger.warning("[API] Falling back to web")

#     web_data = search_web(query)

#     # -------------------------------
#     # 🤖 STEP 3: AI
#     # -------------------------------
#     final, source = ask_gemini(query, web_data)

#     logger.info(f"[API] Source: {source}")

#     return {
#         "answer": final,
#         "source": source,
#         "confidence": 0.3,
#         "debug": None
#     }

# improved confidence scoring,added context aware(memory,Keeps last 3 messages),added async function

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

# from rapidfuzz import fuzz
# from sentence_transformers import SentenceTransformer


# # -------------------------------
# # 🧠 MEMORY STORE
# # -------------------------------
# memory_store = {}


# # -------------------------------
# # 🧾 LOGGING SETUP
# # -------------------------------
# logger = logging.getLogger("chatbot")
# logger.setLevel(logging.DEBUG)

# formatter = logging.Formatter(
#     "%(asctime)s - %(levelname)s - %(message)s"
# )

# file_handler = logging.FileHandler("chatbot.log")
# console_handler = logging.StreamHandler()

# file_handler.setFormatter(formatter)
# console_handler.setFormatter(formatter)

# file_handler.setLevel(logging.DEBUG)
# console_handler.setLevel(logging.DEBUG)

# logger.addHandler(file_handler)
# logger.addHandler(console_handler)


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


# # -------------------------------
# # 📊 LOAD DATA
# # -------------------------------
# try:
#     df = pd.read_excel("data.xlsx")
#     logger.info("Excel loaded successfully")
# except Exception as e:
#     logger.error(f"Excel load failed: {e}")
#     exit()


# # -------------------------------
# # 🔍 TEXT CLEANING
# # -------------------------------
# def clean_text(text):
#     return " ".join(text.lower().strip().split())


# # -------------------------------
# # 🔥 EMBEDDINGS
# # -------------------------------
# embedder = SentenceTransformer("all-MiniLM-L6-v2")

# logger.info("Precomputing embeddings...")

# questions = [clean_text(str(q)) for q in df['question']]
# question_embeddings = embedder.encode(questions)

# logger.info("Embeddings ready")


# # -------------------------------
# # 🔥 HYBRID SCORE
# # -------------------------------
# def hybrid_score(query, question, query_emb, question_emb):
#     fuzzy_score = fuzz.ratio(query, question) / 100

#     semantic_score = np.dot(query_emb, question_emb) / (
#         np.linalg.norm(query_emb) * np.linalg.norm(question_emb)
#     )

#     final_score = 0.5 * fuzzy_score + 0.5 * semantic_score

#     return final_score, fuzzy_score, semantic_score


# # -------------------------------
# # 🔥 CONFIDENCE
# # -------------------------------
# def compute_confidence(final, fuzzy, semantic):
#     confidence = (0.5 * final) + (0.25 * fuzzy) + (0.25 * semantic)
#     return float(max(0, min(1, confidence)))


# # -------------------------------
# # 🔥 TOP-K (LOGS RESTORED 🔥)
# # -------------------------------
# def find_top_k(query, k=3):
#     if not query or not query.strip():
#         logger.error("[Top-K] Empty query")
#         return []

#     logger.info(f"[Top-K Hybrid] Query: {query}")

#     query = clean_text(query)
#     query_emb = embedder.encode(query)

#     scores = []

#     for i, q_emb in enumerate(question_embeddings):
#         question = questions[i]

#         final, fuzzy, semantic = hybrid_score(
#             query, question, query_emb, q_emb
#         )

#         logger.debug(
#             f"{question} → final:{float(final)} | fuzzy:{float(fuzzy)} | semantic:{float(semantic)}"
#         )

#         scores.append((final, fuzzy, semantic, df.iloc[i]['answer']))

#     scores.sort(reverse=True, key=lambda x: x[0])

#     logger.info(
#         f"[Top-K Hybrid] Scores: {[float(s[0]) for s in scores[:k]]}"
#     )

#     return scores[:k]


# # -------------------------------
# # 🧠 CONTEXT (LOGS RESTORED 🔥)
# # -------------------------------
# def build_context(results):
#     logger.info("[Context] Building")

#     context = ""
#     max_conf = 0.0

#     for final, fuzzy, semantic, answer in results:
#         if final > 0.5 or fuzzy > 0.75 or semantic > 0.65:
#             context += f"- {answer}\n"

#             conf = compute_confidence(final, fuzzy, semantic)
#             max_conf = max(max_conf, conf)

#             logger.debug(
#                 f"[SELECTED] final:{float(final)} | fuzzy:{float(fuzzy)} | semantic:{float(semantic)} | conf:{float(conf)}"
#             )
#         else:
#             logger.debug(
#                 f"[REJECTED] final:{float(final)} | fuzzy:{float(fuzzy)} | semantic:{float(semantic)}"
#             )

#     if not context:
#         logger.warning("[Context] Empty")

#     return context.strip(), float(max_conf), results


# # -------------------------------
# # 🌐 SMART WEB
# # -------------------------------
# def search_web(query):
#     logger.info(f"[Web] {query}")
#     time.sleep(1)

#     try:
#         with DDGS() as ddgs:
#             results = list(ddgs.text(query, max_results=5))

#         logger.info(f"[Web] Raw results: {len(results)}")

#         if not results:
#             return ""

#         query_emb = embedder.encode(clean_text(query))
#         scored = []

#         for r in results:
#             text = r.get('body', '').strip()
#             if len(text) < 40:
#                 continue

#             emb = embedder.encode(clean_text(text))

#             semantic = np.dot(query_emb, emb) / (
#                 np.linalg.norm(query_emb) * np.linalg.norm(emb)
#             )

#             fuzzy_score = fuzz.ratio(query, text) / 100
#             score = 0.6 * semantic + 0.4 * fuzzy_score

#             logger.debug(f"[Web Score] {float(score)} → {text[:60]}")

#             scored.append((score, text))

#         scored.sort(reverse=True, key=lambda x: x[0])
#         filtered = [t for s, t in scored if s > 0.3]

#         logger.info(f"[Web] Filtered results: {len(filtered)}")

#         return "\n".join(filtered[:2])

#     except Exception as e:
#         logger.error(f"[Web] {e}")
#         return ""


# # -------------------------------
# # 🧠 MEMORY
# # -------------------------------
# def get_memory(session_id):
#     return memory_store.get(session_id, [])

# def update_memory(session_id, user, bot):
#     memory_store.setdefault(session_id, [])
#     memory_store[session_id].append({"user": user, "bot": bot})
#     memory_store[session_id] = memory_store[session_id][-3:]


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
# Rewrite the user's question clearly.

# Conversation:
# {history}

# Question:
# {query}
# """

#     try:
#         res = model.generate_content(prompt)

#         if not res or not res.text:
#             logger.warning("[Rewrite] Empty response")
#             return query

#         rewritten = res.text.strip()

#         if not rewritten:
#             logger.warning("[Rewrite] Invalid rewrite")
#             return query

#         logger.info(f"[Rewrite] Final: {rewritten}")

#         return rewritten

#     except Exception as e:
#         logger.error(f"[Rewrite] {e}")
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
#         logger.warning("[Gemini] Weak context")
#         context = "No reliable context"

#     prompt = f"""
# Use context if useful, otherwise your knowledge.

# History:
# {history}

# Context:
# {context}

# Question:
# {query}
# """

#     try:
#         res = model.generate_content(prompt)

#         if not res or not res.text:
#             logger.warning("[Gemini] Empty response")
#             return context, "internet"

#         logger.info("[Gemini] Success")
#         return res.text, "ai"

#     except Exception as e:
#         logger.error(f"[Gemini] {e}")
#         return context, "internet"


# # -------------------------------
# # 🚀 API (ASYNC SAFE)
# # -------------------------------
# app = FastAPI()

# class ChatRequest(BaseModel):
#     query: str
#     session_id: str


# @app.post("/chat")
# async def chat(request: ChatRequest):
#     try:
#         q = request.query
#         sid = request.session_id

#         logger.info(f"[API] Incoming query: {q}")

#         if not q.strip():
#             return {"error": "Empty query"}

#         query = await asyncio.to_thread(rewrite_query, q, sid)

#         top_k = await asyncio.to_thread(find_top_k, query)
#         context, conf, results = await asyncio.to_thread(build_context, top_k)

#         if context:
#             await asyncio.to_thread(update_memory, sid, q, context)

#             logger.info(f"[API] Source: excel | Confidence: {conf}")

#             return {
#                 "answer": context,
#                 "source": "excel",
#                 "confidence": float(conf)
#             }

#         web_data = await asyncio.to_thread(search_web, query)

#         final, source = await asyncio.to_thread(
#             ask_gemini, query, web_data, sid
#         )

#         await asyncio.to_thread(update_memory, sid, q, final)

#         if results and len(results) > 0:
#             best = results[0]
#             ai_conf = compute_confidence(best[0], best[1], best[2]) * 0.6
#         else:
#             ai_conf = 0.2

#         logger.info(f"[API] Source: {source} | Confidence: {ai_conf}")

#         return {
#             "answer": final,
#             "source": source,
#             "confidence": float(ai_conf)
#         }

#     except Exception as e:
#         logger.error(f"[API ERROR] {e}")
#         return {
#             "error": "Internal server error",
#             "details": str(e)
#         }