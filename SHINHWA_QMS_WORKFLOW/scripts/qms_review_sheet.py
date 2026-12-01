#!/usr/bin/env python3
"""번역 검토표 만들기 (보조 도구, 원본·번역본 수정 없음).

번역 초안(.xlsx)을 사람이 항목별로 검토·기록할 수 있게 '원문 ↔ 번역' 대조표(검토표)를 새 엑셀로 만든다.
- 원본 워크북에서 한글이 들어 있는 셀을 찾아, 번역 워크북의 같은 시트·같은 셀과 짝지어 한 줄씩 적는다.
- '자동 메모' 열: 번역되지 않음 / 새 숫자 / 숫자 줄어듦 / 한글 남음 / 목표 언어 문자 없음(영어 등)을 미리 표시한다
  (회사명 "(주)신화에이치앤티" 한글은 예외). 메모가 있는 줄은 노란색이라 먼저 보면 된다.
- 검토자가 '검토 결과'(적절 / 수정 필요 / 판단 불가), '수정 번역', 메모, 검토자, 검토일을 직접 적는다. 이 도구는 이 값들을
  채우지 않는다(성명·일자·판정을 만들지 않음).
- 검토 후 '수정 번역'은 qms_review_apply.py 로 번역본에 반영한다(새 파일 저장).
- 검토표는 번역 검토 기록이며 문서 승인이 아니다. 원본의 승인 상태와 무관하다. 현지어판 번호·배포는 별도 절차(담당자 결정).
- 인터넷·FreeLLMAPI 가 필요 없다(PC 에서 바로 실행).

사용:
  python scripts/qms_review_sheet.py <원본.xlsx> <번역본.xlsx> [--lang 캄보디아어]
저장: 03_EDIT/AUTO_DRAFT/<번역본 이름>_검토표.xlsx (같은 이름이 있으면 _v2…)
"""
import argparse, math, re, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qms_translate import ROOT, OUT_DIR, free_name, RX_NUM, RX_KO, KEEP_KO, script_range  # noqa: E402

CHOICES = "적절,수정 필요,판단 불가"
OVERALL = "사용 가능,수정 후 사용,사용 불가"


def resolve(p):
    q = Path(p)
    if not q.exists():
        q = ROOT / p
    if not q.is_file():
        sys.exit(f"파일이 없습니다: {p}")
    return q


def auto_notes(orig, tr, lang):
    if tr is None or not str(tr).strip():
        return "번역 없음"
    tr = str(tr)
    if tr == orig:
        return "번역되지 않음(한국어 그대로)"
    out = []
    so, st = Counter(RX_NUM.findall(orig)), Counter(RX_NUM.findall(tr))
    if st - so:
        out.append("새 숫자 생김: " + ", ".join(sorted((st - so).elements())))
    elif so - st:
        out.append("숫자 줄어듦(원문 " + ", ".join(RX_NUM.findall(orig)) + " → 번역 " + (", ".join(RX_NUM.findall(tr)) or "없음") + ")")
    scrub = tr
    for name in KEEP_KO:
        scrub = scrub.replace(name, "")
    if RX_KO.search(scrub):
        out.append("한글 남음")
    rng = script_range(lang or "")
    if rng and re.search(r"[A-Za-z]{3,}", tr) and not re.search(f"[{rng}]", tr):
        out.append("목표 언어 문자 없음(영어 등)")
    return "; ".join(out)


def row_height(*cells_widths):
    lines = 1
    for text, width in cells_widths:
        t = str(text or "")
        n = sum(max(1, math.ceil(len(seg) / max(1.0, width * 0.9))) for seg in t.split("\n"))
        lines = max(lines, n)
    return min(409, 15 * lines + 3)


def main():
    ap = argparse.ArgumentParser(description="번역 검토표 만들기")
    ap.add_argument("original", help="원본(한국어) 워크북 .xlsx")
    ap.add_argument("translated", help="번역 초안 워크북 .xlsx")
    ap.add_argument("--lang", default="", help="목표 언어(번역본 파일명에서 자동 추정; 예: 캄보디아어)")
    a = ap.parse_args()

    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.formatting.rule import CellIsRule

    po, pt = resolve(a.original), resolve(a.translated)
    lang = a.lang
    if not lang:
        m = re.search(r"_번역초안_([^_.]+)", pt.stem)
        lang = m.group(1) if m else ""
    wo, wt = openpyxl.load_workbook(po), openpyxl.load_workbook(pt)

    rows = []
    for ws in wo.worksheets:
        tws = wt[ws.title] if ws.title in wt.sheetnames else None
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if isinstance(v, str) and not v.startswith("=") and RX_KO.search(v):
                    tr = tws[c.coordinate].value if tws is not None else None
                    rows.append((ws.title, c.coordinate, v, tr, auto_notes(v, tr, lang)))
    if not rows:
        sys.exit("원본에서 한글이 들어 있는 셀을 찾지 못했습니다.")
    flagged = sum(1 for r in rows if r[4])

    out = openpyxl.Workbook()
    thin = Side(style="thin", color="999999")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill("solid", fgColor="D9E1F2")
    note_fill = PatternFill("solid", fgColor="FFF2CC")
    in_fill = PatternFill("solid", fgColor="EAF4EA")
    wrap = Alignment(wrap_text=True, vertical="top")
    kh_font = "Khmer UI" if "캄보디아" in lang or "크메르" in lang else None

    # ---- 안내 시트 ----
    g = out.active
    g.title = "안내"
    g.column_dimensions["A"].width = 18
    g.column_dimensions["B"].width = 80
    g["A1"] = f"번역 검토표 ({lang or '번역'})"
    g["A1"].font = Font(size=14, bold=True)
    info = [
        ("상태", "번역 초안 검토 기록 — 문서 승인이 아닙니다(원본 문서의 승인 상태와 무관)."),
        ("원본 파일", po.name),
        ("번역본 파일", pt.name),
        ("검토 항목 수", f"{len(rows)}개 (자동 메모가 있는 항목 {flagged}개 — 노란색)"),
        ("검토 방법", "① '검토표' 시트에서 자동 메모(노란색)가 있는 줄부터 확인합니다.\n"
                     "② '검토 결과'를 적절 / 수정 필요 / 판단 불가 중에서 고릅니다.\n"
                     "③ 수정이 필요하면 '수정 번역'에 올바른 번역을 적고, 이유는 '메모'에 적습니다.\n"
                     "④ 검토자·검토일은 검토한 사람이 직접 적습니다."),
        ("주의", "점검 항목·판정 기준·숫자·단위는 현장에서 쓰이므로 특히 원문과 의미·숫자가 같은지 확인합니다. "
                 "'수정 번역'은 번역 파일에 자동으로 들어가지 않습니다. 검토를 마친 뒤 qms_review_apply.py 로 새 파일(…_검토반영.xlsx)에 반영하거나, 번역본을 직접 고칩니다. "
                 "현지어판 번호 관리·배포는 별도 절차(담당자 결정)입니다."),
    ]
    for i, (k, v) in enumerate(info, start=3):
        g.cell(i, 1, k).font = Font(bold=True)
        g.cell(i, 2, v).alignment = wrap
        g.row_dimensions[i].height = row_height((v, 80))
    r0 = 3 + len(info) + 1
    g.cell(r0, 1, "종합 검토 기록").font = Font(bold=True, size=12)
    for j, k in enumerate(["종합 의견", "검토자", "검토일", "비고"], start=r0 + 1):
        g.cell(j, 1, k).font = Font(bold=True)
        g.cell(j, 2).fill = in_fill
        g.cell(j, 2).border = box
    dv0 = DataValidation(type="list", formula1=f'"{OVERALL}"', allow_blank=True)
    g.add_data_validation(dv0)
    dv0.add(g.cell(r0 + 1, 2))
    g.cell(r0 + 6, 1, "※ 위 칸은 검토자가 직접 기입합니다(이 도구는 값을 채우지 않습니다).").font = Font(italic=True, color="666666")

    # ---- 검토표 시트 ----
    ws = out.create_sheet("검토표")
    heads = ["번호", "시트", "셀", "원문(한국어)", "번역", "자동 메모", "검토 결과", "수정 번역", "메모", "검토자", "검토일"]
    widths = [6, 14, 7, 40, 50, 28, 12, 40, 28, 10, 11]
    for j, (h, w) in enumerate(zip(heads, widths), start=1):
        c = ws.cell(1, j, h)
        c.font = Font(bold=True)
        c.fill = head_fill
        c.border = box
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        ws.column_dimensions[c.column_letter].width = w
    for i, (sh, coord, orig, tr, note) in enumerate(rows, start=2):
        vals = [i - 1, sh, coord, orig, tr if tr is not None else "", note, None, None, None, None, None]
        for j, v in enumerate(vals, start=1):
            c = ws.cell(i, j, v)
            c.alignment = wrap
            c.border = box
            if j in (7, 8, 9, 10, 11):
                c.fill = in_fill
            if j == 6 and note:
                c.fill = note_fill
            if kh_font and j in (5, 8):
                c.font = Font(name=kh_font)
        ws.row_dimensions[i].height = row_height((orig, widths[3]), (tr, widths[4]), (note, widths[5]))
    last = len(rows) + 1
    dv = DataValidation(type="list", formula1=f'"{CHOICES}"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"G2:G{last}")
    ws.conditional_formatting.add(f"G2:G{last}", CellIsRule(operator="equal", formula=['"수정 필요"'], fill=PatternFill("solid", bgColor="F4B6B6")))
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:K{last}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    ws.oddFooter.center.text = "&P / &N"

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = free_name(OUT_DIR / f"{pt.stem}_검토표.xlsx")
    out.save(dest)
    print(f"[검토표] 항목 {len(rows)}개 (자동 메모 {flagged}개)")
    print(f"[완료] {dest}")


if __name__ == "__main__":
    main()
