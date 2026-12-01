#!/usr/bin/env python3
"""번역 초안 도구 (보조 도구, 원본 수정 없음).

한국어 문서(.xlsx / .docx / .md / .txt)의 한글 문구를 FreeLLMAPI(OpenAI 호환)로 번역해 '새 파일'로 저장한다.
- 기본은 미리보기(전송 안 함). --send 를 줘야 전송한다. 전송 전 문서번호·이름·메일을 가린다.
- 셀/문단 단위로 번역하고 구조·서식(첫 글자 서식)·수식·숫자 셀은 그대로 둔다. 수식(=…)과 한글 없는 셀은 건드리지 않는다.
- 항목별 검증(두 단계):
  ① 실패 — 번역문에 원문에 없는 숫자가 새로 생겼거나(예: 5년→6 years) 가림 표기([DOC1] 등)가 다르면 그 항목은
    번역하지 않고 한국어를 유지한다. 모델이 낸 번역은 보고서에 '번역 후보(미검증)'로만 적어 담당자가 채택 여부를 정한다.
  ② 확인 필요 — 원문의 숫자가 번역문에서 줄었을 뿐(예: 1일 1회→1 time per day, 숫자가 말로 바뀐 경우) 새 숫자가
    없거나, 번역문에 한글이 남아 있으면(예: "5년"을 그대로 둠; 회사명 "(주)신화에이치앤티"는 예외),
    또는 목표 언어가 비라틴 문자(크메르·중국·태국·러시아어 등)인데 번역문에 그 문자가 하나도 없으면(영어로 번역된 경우)
    번역을 파일에 반영하되, 보고서 '확인 필요' 표에 원문·번역·사유를 남겨 담당자가 확인한다.
    (숫자가 말로 바뀐 올바른 번역을 실패로 버리지 않기 위한 완화이며, 숫자가 통째로 빠진 오역도 이 표로만 걸러진다.)
- 결과는 초안이다. 담당자(해당 언어 가능자)가 검토·확정한다. 머리글의 '문서상태: <값>' 은 '문서상태: 번역 초안(<값>)'
  (예: 번역 초안(승인완료))으로 바꿔 번역한다 — 괄호 안은 원본 문서의 상태이다. 문서번호·Rev·일자는 번역만 한다.
  원본 번호에 '언어 표기(현지어판)'로 관리하는 방식은 담당자가 결정한다(이 도구가 번호를 만들지 않는다).
- 저장: 03_EDIT/AUTO_DRAFT/<원본명>_번역초안_<언어>.<확장자> (+ 같은 이름의 _보고서.md). 기존 파일은 덮어쓰지 않는다(_v2…).
- xlsx 는 openpyxl 로 다시 저장하므로 사진·도형이 있는 파일은 Pillow 가 없으면 사진이 사라질 수 있다(원본은 그대로).

환경변수는 qms_summarize.py 와 같다(FREELLMAPI_KEY / _URL / _MODEL).

사용:
  python scripts/qms_translate.py 문서.xlsx --lang 베트남어            # 미리보기
  python scripts/qms_translate.py 문서.xlsx --lang 베트남어 --send     # 번역 초안 생성
"""
import argparse, json, re, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qms_summarize import ROOT, mask, unmask, call_llm, LLMError  # noqa: E402

OUT_DIR = ROOT / "03_EDIT" / "AUTO_DRAFT"
RX_KO = re.compile(r"[가-힣]")
RX_NUM = re.compile(r"\d+(?:[.,]\d+)*")
RX_PH = re.compile(r"\[(?:DOC|PERSON|MAIL)\d+\]")
# 번역하지 않고 한국어로 두는 고유명사(회사명). 번역문에 이 문구의 한글이 남아도 '한글 남음' 경고를 내지 않는다.
KEEP_KO = ("(주)신화에이치앤티", "신화에이치앤티")
# 번역본 머리글의 문서상태: '문서상태: 승인완료' → '문서상태: 번역 초안(승인완료)' (번역본은 항상 초안이며, 괄호 안은 원본의 상태)
RX_STATUS = re.compile(r"(문서상태\s*[:：]\s*)([^|\n]+?)(?=\s*(?:\||\n|$))")


def label_status(text):
    """(바뀐 문구, 바뀐 횟수). '문서상태: 값' 의 값을 '번역 초안(값)' 으로 바꾼다."""
    def sub(m):
        val = m.group(2).strip()
        return m.group(0) if val.startswith("번역 초안") else f"{m.group(1)}번역 초안({val})"
    return RX_STATUS.subn(sub, text)


# 비라틴 문자를 쓰는 목표 언어: 번역문에 그 문자가 하나도 없으면(영어로 번역된 경우 등) 확인 필요로 표시한다.
LANG_SCRIPTS = (
    (("캄보디아", "크메르"), "\u1780-\u17ff"),
    (("중국",), "\u4e00-\u9fff"),
    (("일본",), "\u3040-\u30ff\u4e00-\u9fff"),
    (("태국",), "\u0e00-\u0e7f"),
    (("라오",), "\u0e80-\u0eff"),
    (("미얀마", "버마"), "\u1000-\u109f"),
    (("러시아", "우크라이나", "몽골"), "\u0400-\u04ff"),
    (("아랍",), "\u0600-\u06ff"),
    (("힌디", "네팔"), "\u0900-\u097f"),
)
CHUNK = 20  # 한 번에 보내는 항목 수(--chunk 로 조정; 크메르어처럼 응답이 긴 언어는 더 줄인다)


def system_prompt(lang, strict=False):
    extra = (
        f"\n주의: 앞선 번역이 목표 언어({lang})가 아니었거나 한글이 남았습니다. 영어 등 다른 언어를 쓰지 말고 반드시 {lang} 문자로 번역하세요. "
        "항목이 아주 짧아도(예: '승인', '성명:', '일자:') 번역하세요." if strict else "")
    return (
        f"당신은 IATF 16949·ISO 9001 품질문서 전문 번역가입니다. 입력은 한국어 문구의 JSON 배열입니다. "
        f"각 항목을 {lang}로 번역해 같은 길이의 JSON 배열만 출력하세요(설명·코드블록 금지).\n"
        "규칙: ① 항목 수와 순서 유지 ② 숫자는 아라비아 숫자 그대로 두고 새 숫자를 만들지 말 것. 단 숫자에 붙은 단위·기간·횟수 "
        "표현(년, 개월, 일, 회, 시간 등)은 반드시 번역할 것(예: '5년'→'5 years'). 일자 형식, 영문 약어(PFMEA, SPC 등), 코드는 그대로 "
        "(한국어 문자를 번역문에 남기지 말 것; 고유명사만 예외) "
        "③ [DOC1], [PERSON1], [MAIL1] 같은 표기는 그대로 ④ 원문에 없는 내용 추가·삭제 금지 "
        "⑤ 품질 용어는 해당 언어의 표준 용어 사용 ⑥ 번역할 수 없으면 원문 그대로."
        + extra
    )


# ---------- 추출 / 적용 ----------
def load(path):
    ext = path.suffix.lower()
    if ext == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path)
        units = []
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    v = c.value
                    if isinstance(v, str) and not v.startswith("=") and RX_KO.search(v):
                        units.append(((ws.title, c.coordinate), v))
        return ("xlsx", wb), units
    if ext == ".docx":
        import docx
        d = docx.Document(path)
        paras = list(d.paragraphs)
        for t in d.tables:
            for row in t.rows:
                for cell in row.cells:
                    paras.extend(cell.paragraphs)
        seen, units = set(), []
        for p in paras:
            if id(p._p) in seen:
                continue
            seen.add(id(p._p))
            if RX_KO.search(p.text):
                units.append((p, p.text))
        return ("docx", d), units
    if ext in (".md", ".txt"):
        lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
        units = [(i, ln) for i, ln in enumerate(lines) if RX_KO.search(ln)]
        return ("text", lines), units
    sys.exit("지원 형식: .xlsx .docx .md .txt")


def apply(kind, obj, units_out, dest):
    if kind == "xlsx":
        for (sheet, coord), text in units_out:
            obj[sheet][coord].value = text
        obj.save(dest)
    elif kind == "docx":
        for p, text in units_out:
            if p.runs:
                p.runs[0].text = text
                for r in p.runs[1:]:
                    r.text = ""
            else:
                p.add_run(text)
        obj.save(dest)
    else:
        for i, text in units_out:
            obj[i] = text
        dest.write_text("\n".join(obj), encoding="utf-8")


# ---------- 번역 ----------
def parse_array(s, n):
    s = s.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    try:
        arr = json.loads(s)
    except json.JSONDecodeError:
        return None
    return arr if isinstance(arr, list) and len(arr) == n and all(isinstance(x, str) for x in arr) else None


def script_range(lang):
    for keys, rng in LANG_SCRIPTS:
        if any(k in lang for k in keys):
            return rng
    return None


def check(src_masked, out_masked, lang=""):
    """(실패 사유, 경고 사유). 실패: 새 숫자 생김·가림 표기 불일치.
    경고: 원문 숫자가 줄어듦(새 숫자 없음)·번역문에 한글 남음(회사명 제외)·목표 언어 문자가 하나도 없음."""
    sn, on = RX_NUM.findall(src_masked), RX_NUM.findall(out_masked)
    diff = f"원문 {', '.join(sn) or '없음'} / 번역 {', '.join(on) or '없음'}"
    added = Counter(on) - Counter(sn)
    if added:
        return f"새 숫자 생김({', '.join(sorted(added.elements()))}; {diff})", None
    if Counter(RX_PH.findall(src_masked)) != Counter(RX_PH.findall(out_masked)):
        return "가림 표기 불일치", None
    warns = []
    if Counter(sn) - Counter(on):
        warns.append(f"숫자 줄어듦({diff})")
    scrub = out_masked
    for name in KEEP_KO:
        scrub = scrub.replace(name, "")
    left = "".join(RX_KO.findall(scrub))
    if left:
        warns.append(f"번역문에 한글 남음({left[:12]}{'…' if len(left) > 12 else ''})")
    rng = script_range(lang)
    if rng and re.search(r"[A-Za-z]{3,}", RX_PH.sub("", out_masked)) and not re.search(f"[{rng}]", out_masked):
        warns.append("목표 언어 문자가 없음(영어 등 다른 언어로 번역된 듯)")
    return None, "; ".join(warns) or None


def _solve(ms, lang, depth=0, strict=False):
    """가린 문구 목록 → [(번역 또는 None, 오류 사유)] (같은 길이).
    서버 오류·형식 오류가 나면 목록을 반으로 나눠 다시 시도한다(최대 2번 나눔)."""
    err = ""
    for _ in range(2):
        try:
            raw = call_llm(json.dumps(ms, ensure_ascii=False), system=system_prompt(lang, strict), raise_error=True)
        except LLMError as e:
            err = f"서버 오류: {str(e)[:160]}"
            break
        arr = parse_array(raw, len(ms))
        if arr:
            return [(x, "") for x in arr]
        err = "응답 형식 오류"
    if len(ms) > 1 and depth < 2:
        mid = len(ms) // 2
        return _solve(ms[:mid], lang, depth + 1, strict) + _solve(ms[mid:], lang, depth + 1, strict)
    return [(None, err)] * len(ms)


def _lang_bad(warn):
    """경고 사유가 '목표 언어가 아님/한글 남음' 인지(다시 번역해 볼 만한 경우)."""
    return bool(warn) and ("목표 언어 문자가 없음" in warn or "번역문에 한글 남음" in warn)


def translate(units, lang, chunk=CHUNK):
    total, bad_streak = len(units), 0
    masked = [mask(t) for _, t in units]
    outs, errs = [None] * total, [""] * total
    for s in range(0, total, chunk):
        idx = list(range(s, min(s + chunk, total)))
        if bad_streak >= 2:
            sol = [(None, "서버 오류가 반복되어 건너뜀")] * len(idx)
        else:
            sol = _solve([masked[i][0] for i in idx], lang)
        # 이 묶음이 전부 서버 오류면 연속 실패로 센다(2번 연속이면 나머지는 호출하지 않는다).
        bad_streak = bad_streak + 1 if all(o is None and e.startswith("서버 오류") for o, e in sol) else 0
        for k, i in enumerate(idx):
            outs[i], errs[i] = sol[k]
        print(f"  [진행] {min(s + chunk, total)}/{total}", flush=True)

    # 재시도: 목표 언어가 아니거나 한글이 남은 항목만 모아 작은 묶음으로, 더 강한 지시로 다시 번역한다(최대 2회).
    def needs_retry(i):
        if outs[i] is None:
            return False
        why, warn = check(masked[i][0], outs[i], lang)
        return not why and _lang_bad(warn)

    first_bad = [i for i in range(total) if needs_retry(i)]
    for rnd in range(2):
        todo = [i for i in range(total) if needs_retry(i)]
        if not todo:
            break
        print(f"  [재시도] 목표 언어가 아니거나 한글이 남은 항목 {len(todo)}개를 다시 번역합니다({rnd + 1}/2)", flush=True)
        for s in range(0, len(todo), 10):
            part = todo[s:s + 10]
            sol = _solve([masked[i][0] for i in part], lang, strict=True)
            for k, i in enumerate(part):
                new = sol[k][0]
                if new is not None:
                    why, warn = check(masked[i][0], new, lang)
                    if not why and not _lang_bad(warn):  # 더 나아졌을 때만 교체
                        outs[i] = new
    fixed = len([i for i in first_bad if not needs_retry(i)])

    results, failed, warned = [], [], []
    for i, (loc, orig) in enumerate(units):
        out = outs[i]
        if out is None:
            results.append((loc, orig)); failed.append((loc, orig, errs[i], ""))
            continue
        why, warn = check(masked[i][0], out, lang)
        cand = unmask(out, masked[i][1])
        if why:
            # 파일에는 한국어를 유지하고, 모델 후보는 보고서에만 남긴다(미검증).
            results.append((loc, orig)); failed.append((loc, orig, why, cand))
        else:
            results.append((loc, cand))
            if warn:
                warned.append((loc, orig, warn, cand))
    return results, failed, warned, (len(first_bad), fixed)


def free_name(base):
    p, n = base, 2
    while p.exists():
        p = base.with_name(f"{base.stem}_v{n}{base.suffix}")
        n += 1
    return p


def main():
    ap = argparse.ArgumentParser(description="번역 초안 도구(원본 수정 없음)")
    ap.add_argument("file")
    ap.add_argument("--lang", required=True, help="목표 언어 (예: 베트남어, 영어, 중국어)")
    ap.add_argument("--send", action="store_true", help="가린 내용을 FreeLLMAPI 로 실제 전송")
    ap.add_argument("--max-units", type=int, default=500, help="한 번에 번역할 최대 항목 수(기본 500)")
    ap.add_argument("--chunk", type=int, default=CHUNK, help="서버에 한 번에 보내는 항목 수(기본 20; 서버 오류가 나면 줄여 보세요)")
    a = ap.parse_args()

    src = Path(a.file)
    if not src.exists():
        src = ROOT / a.file
    if not src.is_file():
        sys.exit(f"파일이 없습니다: {a.file}")
    (kind, obj), units = load(src)
    if not units:
        sys.exit("번역할 한글 문구가 없습니다.")
    cut = len(units) > a.max_units
    units = units[:a.max_units]
    labeled = 0
    relabeled = []
    for loc, t in units:
        t2, n = label_status(t)
        relabeled.append((loc, t2))
        labeled += n
    units = relabeled
    chars = sum(len(t) for _, t in units)
    print(f"[대상] {src.name}  항목 {len(units)}개{' (최대 개수로 잘림)' if cut else ''}, {chars}자 → {a.lang}")
    if labeled:
        print(f"[문서상태] {labeled}곳을 '번역 초안(원본 상태)'로 바꿔 번역합니다.")
    if not a.send:
        print("\n--- 전송 예정 내용(가린 뒤, 앞 8개; 아직 아무것도 전송하지 않음) ---")
        for _, t in units[:8]:
            print(" ·", mask(t)[0][:100])
        print("\n전송하려면 --send 를 추가하세요.")
        return

    results, failed, warned, (retried, fixed) = translate(units, a.lang, max(1, a.chunk))
    dest = free_name(OUT_DIR / f"{src.stem}_번역초안_{a.lang}{src.suffix}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    apply(kind, obj, results, dest)
    rep = dest.with_name(dest.stem + "_보고서.md")
    rel = lambda p: p.relative_to(ROOT) if p.is_relative_to(ROOT) else p
    lines = [f"# 번역 초안 보고서 ({a.lang})", "", f"- 원본: `{rel(src)}` (수정하지 않음)", f"- 번역본: `{rel(dest)}`",
             f"- 항목: 전체 {len(units)}개 / 번역 반영 {len(units) - len(failed)}개(그중 확인 필요 {len(warned)}개) / 검증 실패(한국어 유지) {len(failed)}개",
             "- 주의: **번역 초안**. 해당 언어 가능한 담당자가 검토·확정해야 하며, 문서번호·Rev·일자 문구는 번역만 했습니다."
             " 현지어판 번호 관리 방식은 담당자가 정합니다."]
    if labeled:
        lines.append(f"- 문서상태: 머리글의 '문서상태: <값>' {labeled}곳을 '문서상태: 번역 초안(<값>)'으로 바꿔 번역했습니다"
                     "(괄호 안은 원본 문서의 상태이며, 번역 내용의 검토·승인 여부가 아닙니다).")
    if retried:
        lines.append(f"- 재시도: 첫 번역에서 목표 언어가 아니거나 한글이 남은 {retried}개 중 {fixed}개를 더 강한 지시로 다시 번역해 해결했습니다"
                     f"(남은 {retried - fixed}개는 아래 '확인 필요' 표).")
    if cut:
        lines.append(f"- 항목이 많아 앞 {a.max_units}개만 처리했습니다(--max-units 로 조정).")
    if failed:
        cell = lambda x, n: " ".join(str(x).split()).replace("|", "/")[:n]
        lines += ["", "## 검증 실패 항목(번역 파일에는 한국어를 그대로 둠)", "",
                  "아래 '번역 후보'는 모델이 낸 **미검증** 번역입니다. 파일에는 반영되지 않았으며, 담당자가 원문과 대조해 "
                  "맞다고 판단하면 직접 해당 위치에 입력하세요(숫자·단위가 원문과 같은지 확인).", "",
                  "| 위치 | 원문 | 번역 후보(미검증) | 사유 |", "|---|---|---|---|"]
        for loc, t, why, cand in failed:
            pos = f"{loc[0]}!{loc[1]}" if isinstance(loc, tuple) else (f"줄 {loc + 1}" if isinstance(loc, int) else "문단")
            lines.append(f"| {pos} | {cell(t, 80)} | {cell(cand, 300) or '(없음)'} | {cell(why, 120)} |")
    if warned:
        cell = lambda x, n: " ".join(str(x).split()).replace("|", "/")[:n]
        lines += ["", "## 확인 필요 항목(번역은 파일에 반영됨)", "",
                  "원문의 숫자가 번역문에서 줄었거나(숫자가 말로 바뀐 경우가 많음) 번역문에 한글이 남은 항목입니다. 의미가 원문과 같은지, "
                  "숫자·단위가 빠지지 않았는지, 번역이 덜 된 부분이 없는지 담당자가 확인하세요.", "",
                  "| 위치 | 원문 | 번역(반영됨) | 사유 |", "|---|---|---|---|"]
        for loc, t, why, cand in warned:
            pos = f"{loc[0]}!{loc[1]}" if isinstance(loc, tuple) else (f"줄 {loc + 1}" if isinstance(loc, int) else "문단")
            lines.append(f"| {pos} | {cell(t, 80)} | {cell(cand, 300)} | {cell(why, 120)} |")
    rep.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if retried:
        print(f"[재시도] 목표 언어가 아니거나 한글이 남은 {retried}개 중 {fixed}개 해결")
    print(f"[완료] {dest}\n[보고서] {rep}\n[검증 실패] {len(failed)}개 (한국어 유지) / [확인 필요] {len(warned)}개 (번역 반영)")


if __name__ == "__main__":
    main()
