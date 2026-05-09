from utils.logger import logger
import time
import os
import json
import sqlite3
import faiss
import numpy as np
from utils.text import clean_text
from sentence_transformers import SentenceTransformer
from rapidfuzz import fuzz
from collections import OrderedDict

embedding_cache = OrderedDict()
MAX_CACHE_SIZE = 1000

questions = []
answers = []
question_embeddings = []
faiss_index = None

embedding_cache = {}

# -------------------------------
# 🔥 EMBEDDINGS
# -------------------------------
embedder = SentenceTransformer("all-MiniLM-L6-v2")

#Load Data
def load_data():
   
    CURRENT_FILE = os.path.abspath(__file__)
    BASE_DIR = os.path.dirname(os.path.dirname(CURRENT_FILE))  # backend/

    db_path = os.path.join(BASE_DIR, "db", "chatbot.db")

    print("🔥 FINAL DB PATH:", db_path)

    if not os.path.exists(db_path):
        raise Exception(f"❌ DB NOT FOUND at {db_path}")

    print("🔍 USING DB PATH:", db_path)
    print("🔍 EXISTS:", os.path.exists(db_path))
    print("🔍 SIZE:", os.path.getsize(db_path) if os.path.exists(db_path) else "NO FILE")

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("SELECT id, question, answer, embedding FROM qa")
    rows = cursor.fetchall()

    conn.close()



    for row in rows:
        q = row[1]
        a = row[2]
        emb = row[3]
        questions.append(clean_text(q))
        answers.append(a)
        question_embeddings.append(np.array(json.loads(emb)))

    return questions, answers, question_embeddings

#FAISS INDEX
def build_faiss_index(embeddings):
    dim = len(embeddings[0])
    index = faiss.IndexFlatL2(dim)


    vectors = np.array(embeddings).astype("float32")
    index.add(vectors)

    return index


#Initialize loaded data
# questions, answers, question_embeddings = load_data()
# faiss_index = build_faiss_index(question_embeddings)
# last_loaded_time = time.time()


# -------------------------------
# REFRESH FUNCTION
# -------------------------------
def get_data():
    global questions, answers, question_embeddings, faiss_index, last_loaded_time

    if not questions or faiss_index is None:
        print("🔄 Loading data from DB...")

        questions, answers, question_embeddings = load_data()
        faiss_index = build_faiss_index(question_embeddings)

        last_loaded_time = time.time()

    return questions, answers, question_embeddings, faiss_index



# -------------------------------
# 🔄 MANUAL REFRESH
# -------------------------------
def refresh_data():
    global questions, answers, question_embeddings, faiss_index

    print("Manual refresh triggered...")

    questions, answers, question_embeddings = load_data()
    faiss_index = build_faiss_index(question_embeddings)

    print("Refresh complete.")



# -------------------------------
# 🔥 HYBRID SCORE
# -------------------------------
def hybrid_score(query, question, query_emb, question_emb):
    fuzzy = fuzz.ratio(query, question) / 100
    # cosine similarity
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

    query = clean_text(query)
    if query in embedding_cache:
        q_emb = embedding_cache[query]
        embedding_cache.move_to_end(query)
    else:
        q_emb = embedder.encode(query).astype("float32")
        embedding_cache[query] = q_emb

        if len(embedding_cache) > MAX_CACHE_SIZE:
            embedding_cache.popitem(last=False)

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

        # normalize distance → similarity (0 to 1)
        dist_sim = 1 / (1 + dist)

        # improved weighted score
        final = (0.7 * semantic) + (0.2 * fuzzy) + (0.1 * dist_sim)

        if semantic > 0.75:
            strength = "strong"
        elif semantic > 0.5:
            strength = "medium"
        else:
            strength = "weak"

        logger.debug(
            f"{question} → final:{final} | dist:{dist} | fuzzy:{fuzzy} | semantic:{semantic}"
        )

        scores.append((final, fuzzy, semantic, strength, answer))

    scores.sort(reverse=True, key=lambda x: x[0])
    return scores[:k]


##context builder
def build_context(results):
    logger.info("[Context] Building")

    context = ""
    max_conf = 0

    for final, fuzzy, semantic, strength, ans in results:
        if strength == "strong" or (strength == "medium" and final > 0.4):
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




