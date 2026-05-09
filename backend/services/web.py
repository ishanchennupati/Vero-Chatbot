from utils.logger import logger
from tavily import TavilyClient
import os

tavily = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))

# -------------------------------
# 🌐 WEB
# -------------------------------
def search_web(query):
    try:
        response = tavily.search(
            query=query,
            search_depth="advanced",   # better quality
            max_results=5
        )

        results = response.get("results", [])

        cleaned = []
        for result in results:
            cleaned.append({
                "title": result.get("title", "").strip(),
                "href": result.get("url", "").strip(),
                "body": " ".join((result.get("content", "")).split()[:120])
            })

        return cleaned[:3]

    except Exception as e:
        logger.error(f"[Tavily] {e}")
        return []

##builds context for web search results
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


##if ai fails web fallback returns raw data of web search results
def format_web_fallback(results):
    snippets = []
    for result in results[:2]:
        title = result.get("title") or "Web result"
        body = " ".join((result.get("body") or "").split()[:40])
        href = result.get("href") or ""

        if href:
            snippets.append(f"{title}: {body}\nSource: {href}")
        else:
            snippets.append(f"{title}: {body}")

    return "\n\n".join(snippets).strip()
