#!/usr/bin/env python3
"""번역 검토표의 '수정 번역' 을 번역본에 반영 (보조 도구, 원본·번역본·검토표 수정 없음).

검토자가 검토표(qms_review_sheet.py 로 만든 .xlsx)의 '수정 번역' 칸에 적은 번역을, 번역 초안 워크북의
같은 시트·같은 셀에 넣어 **새 파일**로 저장한다.
- 반영 대상: '검토 결과' 가 '수정 필요' 이고 '수정 번역' 이 비어 있지 않은 줄만. 그 밖의 줄(적절·판단 불가·미기재)은 건드리지 않는다.
  ('수정 번역' 은 적었는데 '검토 결과' 가 '수정 필요' 가 아니면 반영하지 않고 보고서에 '확인 필요'로 남긴다.)
- 안전장치: 검토표의 '번역' 열 값과 번역본 셀의 현재 값이 다르면(검토표를 만든 뒤 번역본이 바뀐 경우) 그 줄은 건너뛴다.
- 반영 전 수정 번역도 같은 규칙으로 점검한다(숫자 달라짐·한글 남음·목표 언어 문자 없음). 문제가 있어도 검토자의 판단을 존중해
  반영하되 보고서 '주의' 표에 남긴다.
- 기본은 미리보기(저장 안 함). --apply 를 줘야 새 파일을 저장한다. 검토자·검토일·검토 결과는 도구가 채우거나 바꾸지 않는다.
- 이 파일은 번역 검토 반영일 뿐 문서 승인이 아니다. FreeLLMAPI·인터넷이 필요 없다(PC 에서 바로 실행).

사용:
  python scripts/qms_review_apply.py <번역본.xlsx> <검토표.xlsx> [--lang 캄보디아어] [--apply]
저장: 03_EDIT/AUTO_DRAFT/<번역본 이름>_검토반영.xlsx 와 같은 이름의 _보고서.md (같은 이름이 있으면 _v2…)
"""
import argparse, datetime as dt, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qms_translate import OUT_DIR, free_name  # noqa: E402
from qms_review_sheet import resolve, auto_notes  # noqa: E402

NEED = "수정 필요"


def norm(v):
    return "" if v is None else str(v).strip()


def read_review(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    if "검토표" not in wb.sheetnames:
        sys.exit("검토표 시트를 찾지 못했습니다. qms_review_sheet.py 로 만든 파일이 맞는지 확인하세요.")
    ws = wb["검토표"]
    heads = {norm(c.value): i for i, c in enumerate(ws[1])}
    need = ["시트", "셀", "원문(한국어)", "번역", "검토 결과", "수정 번역"]
    miss = [h for h in need if h not in heads]
    if miss:
        sys.exit("검토표 열 제목이 다릅니다(없음: " + ", ".join(miss) + ").")
    rows = []
    for r in ws.iter_rows(min_row=2):
        g = lambda h: norm(r[heads[h]].value) if h in heads else ""
        raw_fix = r[heads["수정 번역"]].value
        rows.append({
            "no": g("번호"), "sheet": g("시트"), "cell": g("셀"), "orig": g("원문(한국어)"),
            "tr": g("번역"), "result": g("검토 결과"), "fix": "" if raw_fix is None else str(raw_fix).strip(),
            "memo": g("메모"), "reviewer": g("검토자"), "date": g("검토일"),
        })
    return rows


def main():
    ap = argparse.ArgumentParser(description="번역 검토표의 수정 번역을 번역본에 반영(새 파일 저장)")
    ap.add_argument("translated", help="번역 초안 워크북 .xlsx")
    ap.add_argument("review", help="검토자가 작성한 검토표 .xlsx")
    ap.add_argument("--lang", default="", help="목표 언어(번역본 파일명에서 자동 추정)")
    ap.add_argument("--apply", action="store_true", help="새 파일로 저장(없으면 미리보기만)")
    a = ap.parse_args()

    import openpyxl

    pt, pr = resolve(a.translated), resolve(a.review)
    lang = a.lang
    if not lang:
        m = re.search(r"_번역초안_([^_.]+)", pt.stem)
        lang = m.group(1) if m else ""

    rows = read_review(pr)
    wb = openpyxl.load_workbook(pt)

    applied, skipped, warned, unconfirmed = [], [], [], []
    for r in rows:
        if not r["fix"]:
            continue
        label = f"{r['sheet']}!{r['cell']}"
        if r["result"] != NEED:
            unconfirmed.append((label, r, f"'검토 결과'가 '{r['result'] or '미기재'}' 입니다('수정 필요'로 바꾸면 반영됩니다)"))
            continue
        if r["sheet"] not in wb.sheetnames:
            skipped.append((label, r, "번역본에 해당 시트가 없음"))
            continue
        cell = wb[r["sheet"]][r["cell"]]
        if not isinstance(cell.value, str) and cell.value is not None:
            skipped.append((label, r, "번역본 셀이 문자열이 아님"))
            continue
        if norm(cell.value) != r["tr"]:
            skipped.append((label, r, "번역본 셀 값이 검토표의 '번역' 과 다름(검토표를 만든 뒤 번역본이 바뀜)"))
            continue
        note = auto_notes(r["orig"], r["fix"], lang)
        if note:
            warned.append((label, r, note))
        applied.append((label, r, cell))

    print(f"[대상] 번역본 {pt.name} / 검토표 {pr.name}")
    print(f"[결과] 반영 {len(applied)}개 / 건너뜀 {len(skipped)}개 / 확인 필요 {len(unconfirmed)}개 / 수정 번역 주의 {len(warned)}개")
    for label, r, why in skipped:
        print(f"  건너뜀 {label}: {why}")
    for label, r, why in unconfirmed:
        print(f"  확인 필요 {label}: {why}")
    for label, r, why in warned:
        print(f"  주의 {label}: {why}")

    if not applied:
        print("반영할 수정 번역이 없습니다." if not (skipped or unconfirmed) else "반영된 항목이 없어 저장하지 않습니다.")
        return
    if not a.apply:
        print("미리보기입니다. 저장하려면 --apply 를 추가하세요.")
        return

    # 사진이 있는 워크북은 Pillow 없이 다시 저장하면 사진이 사라진다(이전 배포 사고 사례)
    has_images = any(getattr(ws, "_images", None) for ws in wb.worksheets)
    if has_images:
        try:
            import PIL  # noqa: F401
        except ImportError:
            sys.exit("번역본에 사진이 있는데 Pillow 가 없어 저장하면 사진이 사라집니다. `pip install Pillow` 후 다시 실행하세요.")

    for label, r, cell in applied:
        cell.value = r["fix"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = free_name(OUT_DIR / f"{pt.stem}_검토반영.xlsx")
    wb.save(dest)

    def line(label, r, extra=""):
        t = lambda s: s.replace("|", "\\|").replace("\n", " ")
        return f"| {label} | {t(r['orig'][:40])} | {t(r['tr'][:40])} | {t(r['fix'][:40])} | {t(extra)} |"

    head = "| 위치 | 원문 | 기존 번역 | 수정 번역 | 비고 |\n|---|---|---|---|---|\n"
    lines = [
        "# 검토 반영 보고서 (번역 초안)",
        "",
        f"- 번역본: `{pt.name}`",
        f"- 검토표: `{pr.name}`",
        f"- 결과 파일: `{dest.name}`",
        f"- 생성: {dt.datetime.now():%Y-%m-%d %H:%M:%S}",
        f"- 반영 {len(applied)}개 / 건너뜀 {len(skipped)}개 / 확인 필요 {len(unconfirmed)}개 / 수정 번역 주의 {len(warned)}개",
        "- 주의: 이 파일은 번역 검토 반영본이며 문서 승인이 아닙니다. 번역 내용(의미)은 해당 언어 담당자가 최종 확인하고, "
        "현지어판 번호 관리·배포는 별도 절차(담당자 결정)입니다. 검토자·검토일·검토 결과는 이 도구가 채우지 않았습니다.",
        "",
        "## 반영한 항목",
        head + "\n".join(line(l, r, r["memo"]) for l, r, _ in applied),
    ]
    if warned:
        lines += ["", "## 수정 번역 주의(반영했지만 담당자 재확인)", head + "\n".join(line(l, r, n) for l, r, n in warned)]
    if skipped:
        lines += ["", "## 건너뛴 항목", head + "\n".join(line(l, r, why) for l, r, why in skipped)]
    if unconfirmed:
        lines += ["", "## 확인 필요('수정 번역'은 있으나 '검토 결과'가 '수정 필요'가 아님)", head + "\n".join(line(l, r, why) for l, r, why in unconfirmed)]
    rep = free_name(OUT_DIR / f"{dest.stem}_보고서.md")
    rep.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[완료] {dest}")
    print(f"[보고서] {rep}")
    print("검토표와 같은 원본·번역본으로 qms_review_sheet.py 를 다시 실행하면 반영 결과를 확인할 수 있습니다.")


if __name__ == "__main__":
    main()
