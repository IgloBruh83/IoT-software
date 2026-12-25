VERSION = "1.2.0"
WIN = 10
K = 4.0


def decide(value, window, limit):
    score = None
    if len(window) == WIN:
        mean = sum(window) / WIN
        variance = sum((x - mean) ** 2 for x in window) / WIN
        score = abs(value - mean) / max(variance ** 0.5, 1.0)
        window.pop(0)
    window.append(value)

    if value > limit:
        reason = "limit"
    elif score is not None and score > K:
        reason = "spike"
    else:
        reason = ""
    return reason, round(score, 3) if score is not None else None
