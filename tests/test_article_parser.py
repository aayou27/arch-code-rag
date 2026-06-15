from src.ingestion.article_parser import parse_articles_from_text


def test_parse_article_with_letter_suffix() -> None:
    text = "1.0.1\n为预防建筑火灾、减少火灾危害,制定本规范。\n1.0.2 建筑在规划、设计、施工、使用和维护中的防火必须执行本规范。"

    articles = parse_articles_from_text(text, extraction_method="test")

    assert [article.article_no for article in articles] == ["1.0.1", "1.0.2"]
    assert "建筑火灾" in articles[0].content


def test_parser_ignores_front_matter_and_explanations(tmp_path) -> None:
    text = """[[PAGE:1]]
公告
现行工程建设标准相关强制性条文同时废止。
一、《其他规范》 GB 50000 - 2010 第 3. 0. 1 条。
[[PAGE:2]]
目次
1 总则
[[PAGE:3]]
1 总则
1. 0. 1 为保障住宅项目质量，制定本规范。
1. 0. 2 住宅项目建设必须执行本规范。
[[PAGE:4]]
起草说明
四、条文说明
1. 0. 1 本条规定了规范的制定目的。
"""

    report_path = tmp_path / "report.json"
    articles = parse_articles_from_text(
        text,
        extraction_method="test",
        standard_name="《测试规范》",
        standard_code="GB 99999-2026",
        source_file="test.pdf",
        report_path=report_path,
    )

    assert [article.article_no for article in articles] == ["1.0.1", "1.0.2"]
    assert articles[0].page_start == 3
    assert "本条规定了" not in articles[0].content
    assert report_path.exists()


def test_parser_prefers_normative_article_over_duplicate_explanation() -> None:
    text = """1 总则
1.0.1 为保障住宅项目质量，制定本规范。
起草说明
四、条文说明
1.0.1 本条规定了规范的制定目的，说明性文字不作为规范正文。
"""

    articles = parse_articles_from_text(text, extraction_method="test")

    assert len(articles) == 1
    assert articles[0].article_no == "1.0.1"
    assert articles[0].content == "为保障住宅项目质量,制定本规范。"
