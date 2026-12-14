from backend.app.search.embeddings import embed_text


def test_embedding_is_normalized_and_deterministic():
    first = embed_text("Invoice from Acme, total 20")
    second = embed_text("Invoice from Acme, total 20")
    assert first == second
    assert abs(sum(value * value for value in first) - 1.0) < 1e-9


def test_empty_embedding_has_fixed_dimensions():
    assert embed_text("") == [0.0] * 256