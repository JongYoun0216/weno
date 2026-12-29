from app import summary_check
from tests.mock_timely import MEETING

GOOD = """# 회의

## 1. 회의 요약
요약

## 2. 결정사항
언급 없음

## 3. 액션 아이템
| 액션 아이템 | 담당자 | 마감일 |
|---|---|---|
| 가 | 나 | 미정 |

## 4. 주요 논의 사항
### 안건
- 의견

## 5. 다음 회의 안건
언급 없음
"""


def test_expected_frame_has_no_problems():
    assert summary_check.problems(GOOD) == []
    assert summary_check.problems(MEETING) == []
    # 액션 아이템이 없는 회의는 표 대신 "언급 없음"이어도 된다
    assert summary_check.problems(GOOD.replace("| 액션 아이템 | 담당자 | 마감일 |\n|---|---|---|\n| 가 | 나 | 미정 |", "언급 없음")) == []


def test_heading_variants_are_normalised_but_content_is_untouched():
    messy = GOOD.replace("## 2. 결정사항", "## 결정 사항").replace("## 3. 액션 아이템", "## 3) 액션아이템").replace(
        "## 5. 다음 회의 안건", "## 5. 다음 회의 안건 "
    ) + "\n## 6. 일정\n| 일정 | 날짜 | 시간 | 비고 |\n"
    fixed = summary_check.normalize(messy)
    assert "## 2. 결정사항\n" in fixed and "## 3. 액션 아이템\n" in fixed and "\n## 일정\n" in fixed
    assert "### 안건" in fixed and "| 가 | 나 | 미정 |" in fixed
    assert summary_check.problems(fixed) == []
    assert summary_check.normalize(GOOD) == GOOD


def test_departures_from_the_frame_are_reported():
    assert summary_check.problems("## 1. 회의 요약\n요약") [0] == "맨 위에 회의 제목이 없습니다"
    missing = GOOD.replace("## 5. 다음 회의 안건\n언급 없음\n", "")
    assert summary_check.problems(missing) == ["'5. 다음 회의 안건' 항목이 없습니다"]
    empty = GOOD.replace("## 2. 결정사항\n언급 없음", "## 2. 결정사항\n")
    assert summary_check.problems(empty) == ["'2. 결정사항' 항목이 비어 있습니다"]
    swapped = GOOD.replace("## 1. 회의 요약", "## X").replace("## 2. 결정사항", "## 1. 회의 요약").replace("## X", "## 2. 결정사항")
    assert "항목의 순서가 정해진 틀과 다릅니다" in summary_check.problems(swapped)
    extra = GOOD + "\n## 느낀 점\n좋았다\n"
    assert summary_check.problems(extra) == ["틀에 없는 항목이 있습니다: 느낀 점"]
    bullets = GOOD.replace("| 액션 아이템 | 담당자 | 마감일 |\n|---|---|---|\n| 가 | 나 | 미정 |", "- 가 (나)")
    assert summary_check.problems(bullets) == ["액션 아이템이 '액션 아이템 | 담당자 | 마감일' 표로 적혀 있지 않습니다"]
