from app import schedule

SUMMARY = """# 캡스톤 3차 회의

## 논의 내용
### 데모 일정
교수님이 1월 둘째 주 금요일에 중간 시연을 하자고 했다.

## 일정
| 일정 | 날짜 | 시간 | 비고 |
|---|---|---|---|
| **다음 회의** | 2026-12-29 | 16:00 | 같은 시간 |
| 스키마 초안 마감 | 2026년 12월 27일 | | 참석자 3 |
| 중간 시연 | | | 1월 둘째 주 금요일 |
| 발표 연습 | 1월 5일쯤 | 오후 2시 반 | |
| | 2026-12-31 | | 이름 없는 줄 |

## 남은 논의
- 배포 위치
"""


def test_schedule_table_becomes_candidates():
    items = schedule.candidates(SUMMARY)
    assert items == [
        {"kind": "event", "title": "다음 회의", "date": "2026-12-29", "time": "16:00", "note": "같은 시간"},
        {"kind": "event", "title": "스키마 초안 마감", "date": "2026-12-27", "time": "", "note": "참석자 3"},
        {"kind": "event", "title": "중간 시연", "date": "", "time": "", "note": "1월 둘째 주 금요일"},
        # 날짜로 읽지 못한 글은 메모에 남긴다
        {"kind": "event", "title": "발표 연습", "date": "", "time": "14:30", "note": "(날짜: 1월 5일쯤)"},
    ]
    assert schedule.key(items[0]) == "다음 회의|2026-12-29|16:00"


def test_no_schedule_section_means_no_candidates():
    assert schedule.candidates("# 제목\n\n## 결정 사항\n| 결정 | 날짜 |\n|---|---|\n| 가 | 2026-12-30 |\n") == []
    # 예전 틀의 "할 일" 표도 마감일이 날짜면 액션 아이템 후보로 읽는다
    old_frame = schedule.candidates("## 할 일\n| 할 일 | 담당 | 기한 |\n|---|---|---|\n| 가 | 나 | 2026-12-30 |\n")
    assert [(i["kind"], i["title"], i["note"]) for i in old_frame] == [("action", "가", "담당: 나")]
    # "일정"이 들어간 다른 제목 아래의 표는 읽지 않는다
    lookalike = "## 데모 일정\n| 일정 | 날짜 |\n|---|---|\n| 시연 | 2027-01-08 |\n"
    assert schedule.candidates(lookalike) == []
    assert schedule.candidates("") == []
    # 제목에 번호가 붙어 있어도 읽는다
    numbered = "## 6. 일정\n| 일정 | 날짜 | 시간 | 비고 |\n|---|---|---|---|\n| 시연 | 2027-01-15 | 10:00 | |\n"
    assert [(i["title"], i["date"]) for i in schedule.candidates(numbered)] == [("시연", "2027-01-15")]


def test_action_item_deadlines_are_offered_separately():
    summary = """## 3. 액션 아이템
| 액션 아이템 | 담당자 | 마감일 |
|---|---|---|
| 설문 문항 초안 공유 | 이현민 | 2027-01-03 |
| 영수증 보관 | 이민기 | 미정 |
| 필기 비교 | 미정 | 2027-01-10 |

## 일정
| 일정 | 날짜 | 시간 | 비고 |
|---|---|---|---|
| 다음 회의 | 2027-01-04 | 20:30 | |
"""
    items = schedule.candidates(summary)
    assert [(i["kind"], i["title"], i["date"], i["note"]) for i in items] == [
        ("event", "다음 회의", "2027-01-04", ""),
        ("action", "설문 문항 초안 공유", "2027-01-03", "담당: 이현민"),  # 마감일이 날짜인 것만
        ("action", "필기 비교", "2027-01-10", ""),
    ]
    assert schedule.key(items[1]) == "action|설문 문항 초안 공유|2027-01-03|"
    assert schedule.key(items[0]) == "다음 회의|2027-01-04|20:30"


def test_dates_and_times_are_normalised():
    assert schedule.parse_date("2026.12.29") == "2026-12-29"
    assert schedule.parse_date("2026/1/5 (화)") == "2026-01-05"
    assert schedule.parse_date("2026-02-30") == ""  # 없는 날짜
    assert schedule.parse_date("다음 주") == ""
    assert schedule.parse_time("오후 4:00") == "16:00"
    assert schedule.parse_time("오전 12시") == "00:00"
    assert schedule.parse_time("9시 5분") == "09:05"
    assert schedule.parse_time("25:00") == ""
    assert schedule.parse_time("미정") == ""
