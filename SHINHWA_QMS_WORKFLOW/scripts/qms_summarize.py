#!/usr/bin/env python3
"""점검 결과 요약기 (보조 도구, 읽기 전용).

qms_workflow.py 의 점검 보고서(.md)를 읽어 FreeLLMAPI(OpenAI 호환 서버)로 요약한다.
- 기본은 미리보기(dry-run): 외부로 보낼 내용(마스킹 후)만 보여 주고 아무것도 전송하지 않는다.
- --send 를 줘야 실제 전송한다. 전송 전 문서번호·사람 이름·메일 주소를 가린다.
- 요약은 참고용이다. PASS/HOLD/FAIL 판정, 승인, 번호, 일자, 보존기간은 바꾸지 않는다.
- 서버가 꺼져 있거나 키가 없어도 다른 QMS 명령에는 영향이 없다(이 파일은 독립 실행).

환경변수(프로젝트 파일에 쓰지 말 것):
  FREELLMAPI_KEY   FreeLLMAPI 통합 API 키 (필수, --send 일 때)
  FREELLMAPI_URL   기본 http://localhost:3001/v1
  FREELLMAPI_MODEL 기본 auto (서버 라우터가 고름)

사용:
  python scripts/qms_summarize.py 02_REVIEW/qms_release_gate_v9.md            # 미리보기
  python scripts/qms_summarize.py 02_REVIEW/qms_release_gate_v9.md --send     # 요약 생성
"""
import argparse, datetime as dt, json, os, re, sys, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "12_OUTPUT" / "REPORTS"
MAX_CHARS = 12000

# 문서번호: SH-FM-101, SH-QP-018, SH-QM-001-A01, SH-FM-101-121 등
RX_DOC = re.compile(r"\bSH-(?:QM|QP|WI|FM)-\d{2,3}(?:-(?:A\d{2}|\d{2,3}))?\b")
RX_MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# 사람 이름: 한글 2~4자 + 직책 (예: 김주태 이사, 이광재 부장)
TITLES = "대표이사|이사|상무|전무|부장|차장|과장|대리|주임|사원|팀장|책임|선임|매니저"
RX_NAME = re.compile(rf"([가-힣]{{2,4}})(\s?)({TITLES})")
# 직책만 있는 흔한 단어가 이름으로 잡히지 않도록 제외
NOT_NAME = {"대표", "품질", "생산", "구매", "자재", "개발", "선행", "주관", "작성", "검토", "승인", "관리", "담당", "해당", "각각"}


def mask(text):
    """가리기: 원문→가명 대응표를 돌려준다(전송 후 복원용, 파일로 저장하지 않음)."""
    table = {}

    def sub_factory(prefix, store):
        def _s(m):
            key = m.group(0)
            if key not in store:
                store[key] = f"[{prefix}{len(store) + 1}]"
                table[store[key]] = key
            return store[key]
        return _s

    docs, mails, names = {}, {}, {}
    text = RX_MAIL.sub(sub_factory("MAIL", mails), text)
    text = RX_DOC.sub(sub_factory("DOC", docs), text)

    def name_sub(m):
        who, sp, title = m.group(1), m.group(2), m.group(3)
        if who in NOT_NAME:
            return m.group(0)
        key = who
        if key not in names:
            names[key] = f"[PERSON{len(names) + 1}]"
            table[names[key]] = key
        return f"{names[key]}{sp}{title}"

    text = RX_NAME.sub(name_sub, text)
    return text, table


def unmask(text, table):
    for token, original in table.items():
        text = text.replace(token, original)
    return text


PROMPT = (
    "다음은 품질경영시스템(QMS) 문서 점검 보고서입니다. 한국어로 요약하세요.\n"
    "형식: ① 한 줄 결론(PASS/HOLD/FAIL 건수는 보고서에 있는 숫자 그대로) "
    "② 주요 문제 최대 5개 ③ 담당자가 해야 할 조치 최대 5개.\n"
    "규칙: 보고서에 없는 내용·숫자·날짜·승인자·문서번호를 만들지 마세요. "
    "[DOC1], [PERSON1] 같은 표기는 그대로 두세요. 판정을 바꾸거나 승인 여부를 단정하지 마세요."
)


class LLMError(Exception):
    """서버 호출 실패(재시도 후에도). raise_error=True 로 호출한 쪽이 처리한다."""


RETRY_CODES = (429, 500, 502, 503, 504)
RETRY_WAITS = (2, 5, 10)  # 초. 일시적 오류(502 등)는 이 간격으로 최대 3번 다시 시도한다.


def call_llm(masked_text, system=PROMPT, retries=3, raise_error=False):
    key = os.environ.get("FREELLMAPI_KEY")
    if not key:
        sys.exit("FREELLMAPI_KEY 환경변수가 없습니다. (키는 프로젝트 파일에 쓰지 말고 환경변수로만 설정)")
    url = os.environ.get("FREELLMAPI_URL", "http://localhost:3001/v1").rstrip("/") + "/chat/completions"
    body = {
        "model": os.environ.get("FREELLMAPI_MODEL", "auto"),
        "temperature": 0,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": masked_text},
        ],
    }
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    data, last = None, ""
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.load(r)
            break
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:160]
            except Exception:
                pass
            last = f"HTTP {e.code} {e.reason}" + (f" - {detail}" if detail else "")
            if e.code not in RETRY_CODES:
                break
        except (urllib.error.URLError, OSError, ValueError) as e:
            last = f"연결 오류: {e}"
        if attempt < retries:
            time.sleep(RETRY_WAITS[min(attempt, len(RETRY_WAITS) - 1)])
    if data is None:
        msg = f"FreeLLMAPI 호출 실패({last}). 서버 실행 여부·주소를 확인하세요. QMS 점검 자체는 영향 없음."
        if raise_error:
            raise LLMError(msg)
        sys.exit(msg)
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        msg = f"예상치 못한 응답: {str(data)[:300]}"
        if raise_error:
            raise LLMError(msg)
        sys.exit(msg)


def main():
    ap = argparse.ArgumentParser(description="QMS 점검 보고서 요약기(참고용)")
    ap.add_argument("report", help="요약할 보고서 파일(.md/.txt/.csv)")
    ap.add_argument("--send", action="store_true", help="마스킹한 내용을 FreeLLMAPI 로 실제 전송")
    ap.add_argument("--no-mask", action="store_true", help="가리기 끄기(권장하지 않음; 민감 자료는 사용 금지)")
    a = ap.parse_args()

    src = Path(a.report)
    if not src.is_absolute() and not src.exists():
        src = ROOT / a.report
    if not src.is_file():
        sys.exit(f"파일이 없습니다: {a.report}")
    raw = src.read_text(encoding="utf-8", errors="replace")
    truncated = len(raw) > MAX_CHARS
    raw = raw[:MAX_CHARS]
    if a.no_mask:
        masked, table = raw, {}
    else:
        masked, table = mask(raw)

    print(f"[대상] {src}  ({len(raw)}자{', 앞부분만' if truncated else ''})")
    print(f"[가리기] 문서번호·이름·메일 {len(table)}종 치환" if not a.no_mask else "[가리기] 꺼짐")
    if not a.send:
        print("\n--- 전송 예정 내용(미리보기, 아직 아무것도 전송하지 않음) ---")
        print(masked[:1500] + ("\n…(이하 생략)" if len(masked) > 1500 else ""))
        print("\n전송하려면 --send 를 추가하세요.")
        return

    summary = unmask(call_llm(masked), table)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out = OUT_DIR / f"ai_summary_{src.stem}_{stamp}.md"
    out.write_text(
        f"# AI 요약 (참고용)\n\n- 원본: `{src.relative_to(ROOT) if src.is_relative_to(ROOT) else src}`\n"
        f"- 생성: {dt.datetime.now():%Y-%m-%d %H:%M:%S}\n"
        "- 주의: AI 요약은 참고용이며 PASS/HOLD/FAIL 판정·승인·번호·일자·보존기간을 대체하지 않습니다. "
        "원본 보고서와 대조 후 사용하세요.\n"
        + ("- 원본이 길어 앞 12,000자만 사용했습니다.\n" if truncated else "")
        + "\n---\n\n" + summary.strip() + "\n", encoding="utf-8")
    print(f"[완료] {out}")


if __name__ == "__main__":
    main()
