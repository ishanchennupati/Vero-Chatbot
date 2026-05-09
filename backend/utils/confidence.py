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