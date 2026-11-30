#!/usr/bin/env python3
"""경영 보고 문구 정리기 (보조 도구, 읽기 전용).

13_MANAGEMENT 의 주간·월간 보고서(.md)를 읽어 문장만 다듬은 '정리안'을 새 파일로 만든다.
- 원본은 수정하지 않는다. 결과는 12_OUTPUT/REPORTS/polish_<보고서명>_<시각>.md 에 저장한다.
- 기본은 미리보기(전송 안 함). --send 를 줘야 FreeLLMAPI 로 전송한다. 전송 전 문서번호·이름·메일을 가린다.
- 숫자 검증: 정리안에 원본에 없는 숫자(수치·일자·건수)가 생기면 '검증 실패'로 표시한다(수치는 바꾸지 않는다).
  원본에 있던 숫자가 빠진 경우도 경고한다.
- 정리안은 초안이다. 담당자가 원본과 대조해 확정한다. 판정·승인·일자는 바꾸지 않는다.
환경변수는 qms_summarize.py 와 같다(FREELLMAPI_KEY / _URL / _MODEL).

사용:
  python scripts/qms_polish.py 13_MANAGEMENT/WEEKLY/weekly_management_20261002_v2.md          # 미리보기
  python scripts/qms_polish.py 13_MANAGEMENT/WEEKLY/weekly_management_20261002_v2.md --send   # 정리안 생성
"""
import argparse, datetime as dt, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qms_summarize import ROOT, OUT_DIR, MAX_CHARS, mask, unmask, call_llm  # noqa: E402

SYSTEM = (
    "다음은 회사 경영진에게 내는 품질·생산 운영 보고서(마크다운)입니다. "
    "문장을 간결하고 읽기 쉬운 한국어 보고체로 다듬으세요.\n"
    "규칙: ① 마크다운 제목 구조와 항목 순서는 유지 ② 숫자·건수·일자·상태(PASS/HOLD/FAIL/OPEN/NO_DATA)는 "
    "한 글자도 바꾸거나 추가·삭제하지 말 것 ③ 보고서에 없는 사실·원인·결론·승인 여부를 만들지 말 것 "
    "④ [DOC1], [PERSON1], [MAIL1] 같은 표기는 그대로 둘 것 ⑤ {'NO_DATA': 1} 같은 딕셔너리 표기는 "
    "'자료 없음(NO_DATA) 1건'처럼 풀어 쓰되 숫자는 그대로. 설명이나 머리말 없이 본문만 출력."
)

RX_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def numbers(text):
    from collections import Counter
    return Counter(RX_NUM.findall(text))


def main():
    ap = argparse.ArgumentParser(description="경영 보고 문구 정리기(초안)")
    ap.add_argument("report", help="정리할 보고서(.md)")
    ap.add_argument("--send", action="store_true", help="가린 내용을 FreeLLMAPI 로 실제 전송")
    a = ap.parse_args()

    src = Path(a.report)
    if not src.exists():
        src = ROOT / a.report
    if not src.is_file():
        sys.exit(f"파일이 없습니다: {a.report}")
    raw = src.read_text(encoding="utf-8", errors="replace")
    truncated = len(raw) > MAX_CHARS
    raw = raw[:MAX_CHARS]
    masked, table = mask(raw)

    print(f"[대상] {src}  ({len(raw)}자{', 앞부분만' if truncated else ''})")
    print(f"[가리기] 문서번호·이름·메일 {len(table)}종 치환")
    if not a.send:
        print("\n--- 전송 예정 내용(미리보기, 아직 아무것도 전송하지 않음) ---")
        print(masked[:1500] + ("\n…(이하 생략)" if len(masked) > 1500 else ""))
        print("\n전송하려면 --send 를 추가하세요.")
        return

    out_masked = call_llm(masked, system=SYSTEM)
    src_n, out_n = numbers(masked), numbers(out_masked)
    added = sorted((out_n - src_n).keys())
    dropped = sorted((src_n - out_n).keys())
    text = unmask(out_masked, table)

    status = "검증 통과(원본에 없는 숫자 없음)"
    if added:
        status = f"**검증 실패 — 원본에 없는 숫자 {', '.join(added)} 가 생겼습니다. 사용하지 마세요.**"
    notes = []
    if dropped:
        notes.append(f"- 경고: 원본에 있던 숫자 {', '.join(dropped)} 가 정리안에서 빠졌거나 줄었습니다. 원본과 대조하세요.")
    if truncated:
        notes.append("- 원본이 길어 앞 12,000자만 사용했습니다.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"polish_{src.stem}_{dt.datetime.now():%Y%m%d_%H%M%S}.md"
    rel = src.relative_to(ROOT) if src.is_relative_to(ROOT) else src
    out.write_text(
        f"# 경영 보고 문구 정리안 (초안)\n\n- 원본: `{rel}` (수정하지 않음)\n"
        f"- 생성: {dt.datetime.now():%Y-%m-%d %H:%M:%S}\n- 숫자 검증: {status}\n"
        + "\n".join(notes) + ("\n" if notes else "")
        + "- 주의: 초안입니다. 담당자가 원본과 대조해 확정하며, 판정·승인·일자·수치를 대체하지 않습니다.\n\n---\n\n"
        + text.strip() + "\n", encoding="utf-8")
    print(f"[숫자 검증] {'실패: ' + ', '.join(added) if added else '통과'}" + (f" / 누락 경고: {', '.join(dropped)}" if dropped else ""))
    print(f"[완료] {out}")
    if added:
        sys.exit(1)


if __name__ == "__main__":
    main()
