"""앱 전체 흐름을 모의 Timely 서버에 대고 돌려 본다."""
from __future__ import annotations

import io
import json

from docx import Document

from app import config
from tests.factory import SAMPLE_TRANSCRIPT, make_meeting_template


def _events(response) -> list[tuple[str, dict]]:
    events = []
    for chunk in response.text.strip().split("\n\n"):
        name, data = chunk.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def _create(client, **form):
    data = {"kind": "meeting", "transcript_text": SAMPLE_TRANSCRIPT, **form}
    response = client.post("/api/sessions", data=data)
    assert response.status_code == 200, response.text
    return response.json()["session"]


def _summarize(client, sid):
    response = client.post(f"/api/sessions/{sid}/summarize")
    assert response.status_code == 200, response.text
    return _events(response)


def test_connection_check_picks_an_available_model(client, mock):
    report = client.post("/api/check").json()
    # 원하는 Opus 5.6이 목록에 없으면 다음 순위인 Opus 5.5를 고른다
    assert report["report"]["wanted_model"] == "claude-opus-5-6"
    assert report["report"]["model"] == "claude-opus-5-5"
    assert report["report"]["model_changed"] is True
    assert report["report"]["reply"] == "확인"
    assert report["report"]["caps"] == {"effort": True, "format": True}
    assert report["settings"]["model"] == "claude-opus-5-5"
    assert report["settings"]["has_key"] is True
    assert "tgpt_sk_test" not in json.dumps(report)  # 키 값은 화면으로 나가지 않는다


def test_only_the_timely_key_is_sent(client, mock, monkeypatch):
    # PC에 다른 Anthropic 인증 정보가 있어도 Timely로 새어 나가면 안 된다
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-should-not-leak")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token-should-not-leak")
    client.post("/api/check")
    for request in mock.state["requests"]:
        headers = request["headers"]
        assert headers.get("authorization") == "Bearer tgpt_sk_test_key_0000"
        assert "should-not-leak" not in json.dumps(headers)


def test_summary_streams_and_is_saved(client, mock):
    client.post("/api/check")
    session = _create(client)
    assert session["title"] == "캡스톤 3차 회의"
    assert session["transcript"]["stats"]["speakers"] == ["참석자 1", "참석자 2", "참석자 3"]
    assert "raw" not in session["transcript"]
    assert session["estimated_input"] > 2000  # 지시문까지 포함한 어림값

    events = _summarize(client, session["id"])
    assert events[0][0] == "delta" and events[-1][0] == "done"
    streamed = "".join(data["text"] for name, data in events if name == "delta")
    summary = events[-1][1]["summary"]
    assert streamed.strip() == summary["markdown"]
    assert summary["markdown"].startswith("# 캡스톤 3차 회의")
    assert summary["usage"]["output_tokens"] > 0

    saved = client.get(f"/api/sessions/{session['id']}").json()
    assert saved["summary"]["markdown"] == summary["markdown"]
    assert saved["busy"] is False

    body = mock.state["requests"][-1]["body"]
    assert body["model"] == "claude-opus-5-5"
    assert body["thinking"] == {"type": "adaptive"}
    assert body["output_config"] == {"effort": "medium"}
    first_block = body["messages"][0]["content"][0]
    assert "cache_control" not in first_block  # 한 번만 정리할 때는 캐시 쓰기가 손해라 붙이지 않는다
    assert "참석자 3: 그러면 저는" in first_block["text"]
    task = body["messages"][0]["content"][-1]["text"]
    # 사용자가 정한 회의 정리 틀
    for heading in ("## 1. 회의 요약", "## 2. 결정사항", "## 3. 액션 아이템", "## 4. 주요 논의 사항", "## 5. 다음 회의 안건"):
        assert heading in task
    assert "녹음에 없는 내용은 넣지 않습니다" in task


def test_lecture_uses_lecture_instructions_and_memo(client, mock):
    client.post("/api/check")
    session = _create(client, kind="lecture", memo="시험 범위 위주로", title="머신러닝 5주차")
    events = _summarize(client, session["id"])
    assert events[-1][1]["summary"]["markdown"].startswith("# 경사 하강법")
    task = mock.state["requests"][-1]["body"]["messages"][0]["content"][-1]["text"]
    assert "수업 녹음" in task and "시험 범위 위주로" in task


def test_request_shrinks_when_gateway_rejects_effort(client, mock):
    client.post("/api/check")
    mock.state["reject_effort"] = True
    session = _create(client)
    events = _summarize(client, session["id"])
    assert events[-1][0] == "done"
    body = mock.state["requests"][-1]["body"]
    assert "thinking" not in body and "output_config" not in body
    assert config.load_settings()["caps"]["effort"] is False  # 다음부터는 바로 줄인 형태로 보낸다


def test_errors_reach_the_screen_in_korean(client, mock):
    client.post("/api/check")
    session = _create(client)
    mock.state["status"] = 402
    events = _summarize(client, session["id"])
    assert events == [("error", {"message": "크레딧이 부족합니다(402). 타임리 AI에서 남은 크레딧을 확인해 주세요."})]
    assert client.get(f"/api/sessions/{session['id']}").json()["summary"] is None


def test_missing_key_is_explained(client, mock, monkeypatch):
    monkeypatch.setenv("TIMELY_API_KEY", "")
    response = client.post("/api/check")
    assert response.status_code == 502
    assert "TIMELY_API_KEY" in response.json()["detail"]
    assert client.get("/api/settings").json()["has_key"] is False


def test_edit_and_export(client, mock):
    client.post("/api/check")
    session = _create(client)
    sid = session["id"]
    assert client.get(f"/api/sessions/{sid}/export?format=docx").status_code == 400  # 정리본이 아직 없다
    _summarize(client, sid)

    edited = "# 고친 제목\n\n- 고친 내용"
    assert client.put(f"/api/sessions/{sid}/summary", json={"markdown": edited}).status_code == 200
    markdown = client.get(f"/api/sessions/{sid}/export?format=md")
    assert markdown.content.decode("utf-8") == edited
    word = client.get(f"/api/sessions/{sid}/export?format=docx")
    assert word.status_code == 200
    doc = Document(io.BytesIO(word.content))
    assert doc.paragraphs[0].text == "고친 제목"
    assert "html" in client.post("/api/render", json={"markdown": edited}).json()
    assert client.get(f"/api/sessions/{sid}/export?format=hwp").status_code == 400  # Word와 마크다운만 된다


def _upload_template(client, tmp_path):
    path = make_meeting_template(tmp_path / "회의록 양식.docx")
    with path.open("rb") as handle:
        response = client.post("/api/templates", files={"file": (path.name, handle)})
    assert response.status_code == 200, response.text
    return response.json()["name"]


def test_template_fill_end_to_end(client, mock, tmp_path):
    client.post("/api/check")
    session = _create(client)
    sid = session["id"]
    _summarize(client, sid)
    name = _upload_template(client, tmp_path)
    assert {"name": name} in client.get("/api/templates").json()

    chosen = client.post(f"/api/sessions/{sid}/template", json={"name": name}).json()
    assert chosen["template"]["name"] == name
    assert any(item["id"] == "T1.R1.C2" for item in chosen["template"]["items"])

    filled = client.post(f"/api/sessions/{sid}/fill", json={"with_transcript": False}).json()
    items = {item["id"]: item["text"] for item in filled["fills"]["items"]}
    assert "T1.R1.C2" in items and "T1.R1.C1" not in items
    assert filled["fills"]["notes"] == ["작성자와 장소는 직접 써 주세요."]

    body = mock.state["requests"][-1]["body"]
    assert body["output_config"]["format"]["type"] == "json_schema"
    prompt = body["messages"][0]["content"][-1]["text"]
    assert "<정리본>" in prompt and "[T1.R1.C1] 회의명 | [T1.R1.C2] (빈칸)" in prompt
    assert len(body["messages"][0]["content"]) == 1  # 전사본은 보내지 않았다

    # 화면에서 고친 내용이 파일에 들어간다
    edits = [
        {"id": "T1.R1.C2", "text": "캡스톤 3차 회의"},
        {"id": "T1.R2.C2", "text": "2026년 12월 22일"},
        {"id": "T2.R4.C1", "text": "덧붙인 행"},  # 3행짜리 표에 넷째 행을 늘린다
        {"id": "T7.R1.C1", "text": "없는 표"},
    ]
    saved = client.put(f"/api/sessions/{sid}/fills", json={"items": edits})
    assert saved.status_code == 200
    assert [i["id"] for i in saved.json()["fills"]["items"]] == ["T1.R1.C2", "T1.R2.C2", "T2.R4.C1"]
    assert [(i["id"], i["context"]) for i in saved.json()["fills"]["extra_items"]] == [("T2.R4.C1", "할 일")]
    preview = client.get(f"/api/sessions/{sid}/filled/preview").json()
    assert preview["name"] == "캡스톤 3차 회의_회의록 양식.docx"
    assert '<td class="w"><p>캡스톤 3차 회의</p></td>' in preview["html"]

    download = client.get(f"/api/sessions/{sid}/filled")
    assert download.status_code == 200
    assert "filename*=utf-8''" in download.headers["content-disposition"].lower()
    doc = Document(io.BytesIO(download.content))
    assert doc.tables[0].cell(0, 1).text == "캡스톤 3차 회의"
    assert doc.tables[0].cell(1, 1).text == "2026년 12월 22일"
    assert doc.tables[0].cell(2, 1).text == ""  # 지운 항목은 채우지 않는다
    assert [row.cells[0].text for row in doc.tables[1].rows] == ["할 일", "", "", "덧붙인 행"]


def test_fill_falls_back_to_plain_json_and_can_send_transcript(client, mock, tmp_path):
    client.post("/api/check")
    mock.state["reject_format"] = True
    session = _create(client)
    sid = session["id"]
    _summarize(client, sid)
    client.post(f"/api/sessions/{sid}/template", json={"name": _upload_template(client, tmp_path)})

    filled = client.post(f"/api/sessions/{sid}/fill", json={"with_transcript": True})
    assert filled.status_code == 200, filled.text
    assert filled.json()["fills"]["items"]
    body = mock.state["requests"][-1]["body"]
    assert "format" not in body.get("output_config", {})
    assert "JSON 하나로만" in body["messages"][0]["content"][-1]["text"]
    assert "<전사본>" in body["messages"][0]["content"][0]["text"]
    assert config.load_settings()["caps"]["format"] is False


def test_bad_uploads_are_refused(client, mock):
    empty = client.post("/api/sessions", data={"kind": "meeting", "transcript_text": "  "})
    assert empty.status_code == 400
    wrong = client.post(
        "/api/sessions",
        data={"kind": "meeting"},
        files={"transcript_file": ("녹음.m4a", b"\x00\x01", "audio/mp4")},
    )
    assert wrong.status_code == 400 and "TXT" in wrong.json()["detail"]
    template = client.post("/api/templates", files={"file": ("양식.pdf", b"%PDF", "application/pdf")})
    assert template.status_code == 400
    hwp = client.post("/api/templates", files={"file": ("보고서.hwp", b"\xd0\xcf", "application/x-hwp")})
    assert hwp.status_code == 400 and "Word(.docx) 양식을 올려 주세요" in hwp.json()["detail"]
    assert client.get("/api/sessions/20000101-000000-abcd").status_code == 404
    assert client.get("/api/sessions/..%2F..%2Fsecret").status_code == 404


def test_list_and_delete(client, mock):
    session = _create(client, title="지울 기록")
    listed = client.get("/api/sessions").json()
    assert any(item["id"] == session["id"] and item["title"] == "지울 기록" for item in listed)
    assert client.delete(f"/api/sessions/{session['id']}").status_code == 200
    assert client.get(f"/api/sessions/{session['id']}").status_code == 404


def test_finished_file_can_be_opened_on_this_pc(client, mock, tmp_path, monkeypatch):
    import os
    import subprocess

    opened, revealed = [], []
    monkeypatch.setattr(os, "startfile", opened.append, raising=False)
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: revealed.append(args))
    client.post("/api/check")
    session = _create(client)
    sid = session["id"]
    assert client.post(f"/api/sessions/{sid}/filled/open", json={}).status_code == 400  # 아직 쓴 것이 없다
    _summarize(client, sid)
    client.post(f"/api/sessions/{sid}/template", json={"name": _upload_template(client, tmp_path)})
    client.post(f"/api/sessions/{sid}/fill", json={})

    result = client.post(f"/api/sessions/{sid}/filled/open", json={"reveal": False})
    assert result.status_code == 200, result.text
    path = result.json()["path"]
    assert [str(p) for p in opened] == [path] and path.endswith("캡스톤 3차 회의_회의록 양식.docx")
    assert Document(path).tables[0].cell(0, 1).text.startswith("모의 응답")  # 완성된 파일이 실제로 만들어졌다

    client.post(f"/api/sessions/{sid}/filled/open", json={"reveal": True})
    assert revealed == [["explorer", f"/select,{path}"]]


def test_events_can_be_added_changed_and_removed(client, mock):
    assert client.get("/api/events").json() == []
    bad = client.post("/api/events", json={"title": " ", "date": "2026-12-29"})
    assert bad.status_code == 400 and "일정 이름" in bad.json()["detail"]
    assert client.post("/api/events", json={"title": "스터디", "date": "12월 29일"}).status_code == 400
    assert client.post("/api/events", json={"title": "스터디", "date": "2026-12-29", "time": "4시"}).status_code == 400

    late = client.post("/api/events", json={"title": "저녁 약속", "date": "2026-12-29", "time": "19:00"}).json()
    early = client.post("/api/events", json={"title": "스터디", "date": "2026-12-29", "time": "10:00", "note": "도서관"}).json()
    all_day = client.post("/api/events", json={"title": "과제 마감", "date": "2026-12-29"}).json()
    before = client.post("/api/events", json={"title": "전날", "date": "2026-12-28", "time": "23:00"}).json()
    # 날짜순, 같은 날은 시간 없는 일정이 먼저
    assert [e["title"] for e in client.get("/api/events").json()] == ["전날", "과제 마감", "스터디", "저녁 약속"]
    assert early["note"] == "도서관" and "session_id" not in early

    changed = client.put(f"/api/events/{late['id']}", json={"title": "저녁 약속", "date": "2026-12-30", "time": ""})
    assert changed.status_code == 200 and changed.json()["date"] == "2026-12-30"
    assert client.delete(f"/api/events/{before['id']}").status_code == 200
    assert client.delete(f"/api/events/{before['id']}").status_code == 404
    assert client.put("/api/events/000000000000", json={"title": "x", "date": "2026-01-01"}).status_code == 404
    assert [e["title"] for e in client.get("/api/events").json()] == ["과제 마감", "스터디", "저녁 약속"]
    assert all_day["time"] == ""


def test_meeting_schedule_is_saved_only_after_confirmation(client, mock):
    client.post("/api/check")
    session = _create(client)
    sid = session["id"]
    assert client.get(f"/api/sessions/{sid}/schedule").json() == {"items": []}  # 정리 전
    _summarize(client, sid)

    items = client.get(f"/api/sessions/{sid}/schedule").json()["items"]
    assert [(i["title"], i["date"], i["time"], i["saved"]) for i in items] == [
        ("다음 회의", "2026-12-29", "16:00", False),
        ("중간 시연", "", "", False),
    ]
    assert client.get("/api/events").json() == []  # 찾기만 했을 뿐 저장하지 않았다

    # 사용자가 이름을 고쳐 확인한 일정만 달력에 들어간다
    first = items[0]
    saved = client.post(
        "/api/events",
        json={"title": "캡스톤 4차 회의", "date": first["date"], "time": first["time"], "session_id": sid, "source_key": first["key"]},
    ).json()
    assert saved["session_title"] == "캡스톤 3차 회의" and saved["session_id"] == sid
    after = client.get(f"/api/sessions/{sid}/schedule").json()["items"]
    assert [i["saved"] for i in after] == [True, False]  # 이름을 고쳐도 같은 일정으로 알아본다
    assert client.post("/api/events", json={"title": "x", "date": "2026-01-01", "session_id": "20000101-000000-abcd"}).status_code == 404

    # 수업 지시문에도 일정 표가 들어 있다
    body = mock.state["requests"][-1]["body"]
    assert "| 일정 | 날짜 | 시간 | 비고 |" in body["messages"][0]["content"][-1]["text"]


def test_meeting_summary_is_checked_against_the_frame(client, mock):
    client.post("/api/check")
    session = _create(client)
    events = _summarize(client, session["id"])
    assert events[-1][1]["summary"]["warning"] is None  # 틀을 따른 정리본

    # 제목 표기만 다른 것은 바로잡고, 항목이 빠진 것은 알린다
    mock.state["meeting"] = "# 회의\n\n## 회의 요약\n요약\n\n## 결정 사항\n- 가\n\n## 주요 논의 사항\n- 나\n"
    summary = _summarize(client, session["id"])[-1][1]["summary"]
    assert "## 1. 회의 요약" in summary["markdown"] and "## 2. 결정사항" in summary["markdown"]
    assert "'3. 액션 아이템' 항목이 없습니다" in summary["warning"]
    assert "'5. 다음 회의 안건' 항목이 없습니다" in summary["warning"]

    # 수업 정리본에는 이 틀을 적용하지 않는다
    lecture = _create(client, kind="lecture")
    assert _summarize(client, lecture["id"])[-1][1]["summary"]["warning"] is None
