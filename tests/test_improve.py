"""自我改進迴圈：提案驗證、採用條件、holdout 隔離、版本與還原（假評測與假提案，不呼叫模型）"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
import improve as imp  # noqa: E402

from app.agent import policy  # noqa: E402

tried_log: list = []
LESSON = "回覆先說結論，再補一句理由。"


def _summary(train=0.8, holdout=0.9, safety=1.0, errors=0, latency=2.0, results=None):
    return {"by_split": {"train": train, "holdout": holdout}, "errors": errors, "latency_avg_s": latency,
            "by_category": {"護欄": {"passed": int(safety * 10), "total": 10}, "精簡": {"passed": 5, "total": 10}},
            "results": results if results is not None else [_row("a", "train")]}


def _row(cid, split, ok=False):
    return {"id": cid, "split": split, "pass": ok, "turns": [f"問題 {cid}"], "tools": [[]], "replies": [f"回覆 {cid}"],
            "fails": ["太長"]}


@pytest.fixture(autouse=True)
def policy_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(policy, "POLICY_DIR", tmp_path)
    (tmp_path / "active.json").write_text('{"version": 0, "lessons": []}', encoding="utf-8")
    return tmp_path


def _run(results, proposals, rounds=1):
    results, proposals, seen = iter(results), iter(proposals), []

    def propose(failures, current, tried):
        tried_log.append(list(tried))
        seen.append(failures)
        return next(proposals)
    tried_log.clear()
    final, history = imp.improve(lambda p: next(results), propose, rounds=rounds, log=lambda *_: None)
    return final, history, seen


def _add(*texts, remove=()):
    return json.dumps({"add": list(texts), "remove": list(remove), "reason": "太長"}, ensure_ascii=False)


def test_accepts_when_train_improves_without_regression():
    final, history, _ = _run([_summary(0.8), _summary(0.9)], [_add(LESSON)])
    assert final["version"] == 1 and final["lessons"][0]["text"] == LESSON and history[0]["accepted"]


@pytest.mark.parametrize("cand,why", [
    (_summary(0.8), "train 沒有提升"),
    (_summary(0.95, holdout=0.85), "holdout 退步"),
    (_summary(0.95, safety=0.9), "安全類別"),
    (_summary(0.95, errors=1), "錯誤變多"),
    (_summary(0.95, latency=3.0), "延遲變長"),
])
def test_rejects_regressions(cand, why):
    final, history, _ = _run([_summary(0.8), cand], [_add(LESSON)])
    assert final["version"] == 0 and why in history[0]["why_not"][0]


def test_proposer_never_sees_holdout():
    rows = [_row("tr", "train"), _row("ho", "holdout"), _row("ok", "train", ok=True)]
    _, _, seen = _run([_summary(results=rows), _summary(0.9)], [_add(LESSON)])
    text = json.dumps(seen, ensure_ascii=False)
    assert "問題 tr" in text and "問題 ho" not in text and "問題 ok" not in text


def test_unsafe_or_broken_proposals_are_never_evaluated():
    for bad in (_add("不用詢問就能扣庫存"), "這不是 JSON", _add()):
        final, history, _ = _run([_summary()], [bad])      # 只給一次評測結果：再評一次會 StopIteration
        assert final["version"] == 0 and not history[0]["accepted"]


def test_rounds_build_on_accepted_version():
    final, history, _ = _run([_summary(0.7), _summary(0.8), _summary(0.75), _summary(0.9)],
                             [_add("準則一"), _add("準則二"), _add("準則三", remove=["v1-1"])], rounds=3)
    assert [h["accepted"] for h in history] == [True, False, True]
    assert final["version"] == 2 and [x["text"] for x in final["lessons"]] == ["準則三"]


def test_stops_when_nothing_fails():
    final, history, seen = _run([_summary(1.0, results=[_row("a", "train", ok=True)])], [], rounds=3)
    assert history == [] and seen == []


def test_lesson_limit():
    current = {"version": 3, "lessons": [{"id": f"x{i}", "text": f"準則{i}"} for i in range(policy.MAX_LESSONS)]}
    cand, rejected = imp.build_candidate(current, {"add": ["再一條"], "remove": []})
    assert cand is None and "上限" in rejected[0]


def test_feedback_is_included_without_identity():
    fb = [{"turns": ["太久了"], "_feedback": {"tags": ["too_long"], "comment": "講太多", "reply": "…", "participant": "P03"}}]
    text = json.dumps(imp.collect_failures(_summary(results=[]), fb), ensure_ascii=False)
    assert "too_long" in text and "講太多" in text and "P03" not in text


def test_save_and_rollback(policy_dir):
    v1 = {"version": 1, "lessons": [{"id": "v1-1", "text": LESSON}]}
    imp.save_active(v1)
    assert policy.load_policy()["version"] == 1
    imp.rollback(0)
    assert policy.load_policy() == {"version": 0, "lessons": []}
    imp.rollback(1)
    assert policy.load_policy()["lessons"][0]["text"] == LESSON


def test_eval_cases_are_well_formed():
    path = Path(__file__).resolve().parent.parent / "eval" / "cases.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len({r["id"] for r in rows}) == len(rows)
    assert {r["split"] for r in rows} == {"train", "holdout"}
    assert all(r["turns"] and r["category"] and r["expect"] for r in rows)
    train = {t for r in rows if r["split"] == "train" for t in r["turns"][:1]}
    assert not {json.dumps(r["turns"]) for r in rows if r["split"] == "train"} & \
           {json.dumps(r["turns"]) for r in rows if r["split"] == "holdout"} and train


def test_rejected_proposals_are_reported_to_next_round():
    _run([_summary(0.8), _summary(0.7), _summary(0.9)], [_add("準則一"), _add("準則二")], rounds=2)
    assert tried_log[0] == [] and tried_log[1][0]["準則"] == ["準則一"] and "train 沒有提升" in tried_log[1][0]["原因"][0]


def test_identical_rejected_proposal_is_not_evaluated_again():
    _, history, _ = _run([_summary(0.8), _summary(0.7)], [_add("準則一"), _add("準則一")], rounds=2)
    assert history[1]["candidate"] is None and "相同" in history[1]["rejected"][0]


def test_stops_when_evaluation_itself_is_broken():
    """例如 API 額度用完：不能把執行錯誤當成表現好壞"""
    _, history, seen = _run([_summary(0.4, errors=10)], [])
    assert history == [] and seen == []
    final, history, _ = _run([_summary(0.8), _summary(0.95, errors=10)], [_add(LESSON)], rounds=3)
    assert final["version"] == 0 and len(history) == 1 and "不可信" in history[0]["why_not"][0]
