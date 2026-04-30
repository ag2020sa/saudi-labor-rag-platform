from __future__ import annotations

from scripts.extract_raw_sources import (
    _extract_relevant_body,
    _extract_text_from_html,
    _extract_source_specific_segments,
    _is_low_value_segment,
)


def test_extract_text_from_html_removes_script_noise() -> None:
    html = """
    <html>
      <head><script>console.log('x')</script></head>
      <body>
        <main>
          <h1>Annual Leave</h1>
          <p>Worker is entitled to paid leave.</p>
        </main>
      </body>
    </html>
    """
    text = _extract_text_from_html(html)
    assert "Annual Leave" in text
    assert "Worker is entitled to paid leave." in text
    assert "console.log" not in text


def test_extract_relevant_body_prefers_tail_after_last_modified() -> None:
    text = (
        "Header noise Latest Articles Footer noise Last Modified Date: "
        "2026/04/29 • An employee shall be entitled to annual leave."
    )
    extracted = _extract_relevant_body(text)
    assert extracted.startswith("• An employee shall be entitled")


def test_is_low_value_segment_filters_titles_and_chrome() -> None:
    assert _is_low_value_segment("شروط العمل وظروفه | وزارة الموارد البشرية والتنمية الاجتماعية")
    assert _is_low_value_segment("ماهو النظام المعتمد في استحقاق الإجازة السنوية للعمال؟ | وزارة الموارد البشرية والتنمية الاجتماعية")
    assert not _is_low_value_segment(
        "للعامل الذي يثبت مرضه الحق في إجازة مرضية بأجر عن الثلاثين يوماً الأولى."
    )


def test_extract_text_from_html_prefers_topical_arabic_segment() -> None:
    html = """
    <html>
      <body>
        <h1>شروط العمل وظروفه | وزارة الموارد البشرية والتنمية الاجتماعية</h1>
        <p>للعامل الحق في الحصول على إجازة بأجر لا تقل مدتها عن عشرة أيام.</p>
        <p>للعامل الذي يثبت مرضه الحق في إجازة مرضية بأجر عن الثلاثين يوماً الأولى.</p>
        <p>جميع الحقوق محفوظة لموقع وزارة الموارد البشرية والتنمية الاجتماعية</p>
      </body>
    </html>
    """
    entry = {
        "title": "شروط العمل وظروفه: الإجازة المرضية",
        "keywords": ["الإجازة المرضية", "إجازة مرضية", "تقرير طبي"],
    }
    text = _extract_text_from_html(html, entry)
    assert "إجازة مرضية" in text
    assert "جميع الحقوق محفوظة" not in text
    assert "شروط العمل وظروفه | وزارة الموارد البشرية والتنمية الاجتماعية" not in text


def test_extract_source_specific_segments_prefers_known_probation_paragraph() -> None:
    html = """
    <html>
      <body>
        <p>نص عام لا يخص الموضوع.</p>
        <p>لا يجوز وضع العامل تحت التجربة أكثر من مرة واحدة لدى صاحب عمل واحد.</p>
        <p>فقرة أخرى غير مهمة.</p>
      </body>
    </html>
    """
    entry = {
        "source_id": "probation-period",
        "title": "الفترة التجريبية",
        "keywords": ["فترة التجربة"],
    }
    text = _extract_source_specific_segments(html, entry)
    assert "تحت التجربة" in text
    assert "نص عام" not in text
