from src.retrieval.query_router import route_query


def test_route_exact_query_when_article_number_present() -> None:
    assert route_query("GB 55037-2022 第1.0.1条是什么") == "exact"
    assert route_query("第1.0.2条") == "exact"
    assert route_query("1.0.1") == "exact"


def test_route_hybrid_query_for_natural_language() -> None:
    assert route_query("建筑防火目的是什么") == "hybrid"
