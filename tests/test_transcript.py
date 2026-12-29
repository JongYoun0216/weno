from app import transcript
from tests.factory import SAMPLE_TRANSCRIPT


def test_clova_export_is_split_into_utterances():
    built = transcript.build(SAMPLE_TRANSCRIPT, "회의.txt")
    stats = built["stats"]
    assert stats["utterances"] == 10
    assert stats["speakers"] == ["참석자 1", "참석자 2", "참석자 3"]
    assert stats["duration_sec"] == 12 * 60 + 30
    assert built["preamble"].startswith("캡스톤 3차 회의")
    first = built["utterances"][0]
    assert first == {"speaker": "참석자 1", "start": 0, "text": first["text"]}
    assert first["text"].startswith("자 그러면")


def test_body_line_ending_in_time_is_not_a_header():
    raw = "참석자 1 00:00\n다음 회의는 내일 오후 10:30\n에 하겠습니다.\n\n참석자 2 00:09\n네 알겠습니다.\n"
    utterances, _ = transcript.parse(raw)
    assert len(utterances) == 2
    assert utterances[0].text == "다음 회의는 내일 오후 10:30 에 하겠습니다."


def test_compact_merges_same_speaker_and_thins_time_markers():
    built = transcript.build(SAMPLE_TRANSCRIPT)
    lines = built["compact"].split("\n")
    # 참석자 2가 이어서 한 두 마디는 한 줄로 합쳐진다
    assert sum(line.count("참석자 2:") for line in lines) == 2
    assert any("금요일에 중간 시연" in line and "1월 9일까지" in line for line in lines)
    # 시간 표시는 앞 표시에서 3분 넘게 지난 곳에만 남는다 (06:02와 12:30은 3분이 안 돼 빠진다)
    markers = [line for line in lines if line.startswith("[")]
    assert [m.split("]")[0] + "]" for m in markers] == ["[00:00]", "[03:10]", "[09:48]"]
    assert built["stats"]["compact_chars"] < built["stats"]["raw_chars"]


def test_pasted_plain_text_is_kept_whole():
    raw = "오늘 수업은 경사 하강법을 다뤘다.\n학습률이 크면 발산한다."
    built = transcript.build(raw)
    assert built["stats"]["utterances"] == 1
    assert built["stats"]["speakers"] == []
    assert "경사 하강법" in built["compact"] and "발산한다" in built["compact"]


def test_inline_format_and_exports_without_time():
    inline = "[00:05] 김철수: 안녕하세요\n[00:09] 이영희: 네 반갑습니다\n"
    utterances, _ = transcript.parse(inline)
    assert [(u.speaker, u.start) for u in utterances] == [("김철수", 5), ("이영희", 9)]

    no_time = "참석자 1\n안녕하세요\n\n참석자 2\n반갑습니다\n"
    utterances, _ = transcript.parse(no_time)
    assert [(u.speaker, u.start, u.text) for u in utterances] == [
        ("참석자 1", None, "안녕하세요"),
        ("참석자 2", None, "반갑습니다"),
    ]
