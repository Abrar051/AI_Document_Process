from backend.app.db.repository import DocumentRepository
from backend.app.search.embeddings import embed_text


def semantic_search(repository: DocumentRepository, user_id: str, query: str, limit: int = 10, candidate_limit: int = 200) -> list[dict]:
    query_vector = embed_text(query)
    scored: list[tuple[float, dict]] = []
    for record in repository.all_for_semantic_search(user_id, candidate_limit):
        content = " ".join((record.get("filename", ""), record.get("extracted_text", "")))
        score = sum(left * right for left, right in zip(query_vector, embed_text(content)))
        if score > 0:
            scored.append((score, record))
    scored.sort(key=lambda result: result[0], reverse=True)
    return [{**record, "score": score} for score, record in scored[:limit]]