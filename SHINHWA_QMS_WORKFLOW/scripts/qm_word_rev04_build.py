#!/usr/bin/env python3
"""엑셀 매뉴얼 Rev.04(SH-QM-001) 내용으로 Word 매뉴얼(Rev.03 수정본15 배포본)을 맞춘 초안을 만든다.

- 입력(읽기만): 01_ORIGINAL/SH-QM-001_품질경영매뉴얼_Rev04.xlsx, 05_FINAL/RELEASED/SH-QM-001/Rev03_v2/*수정본15.docx
- 출력: 03_EDIT/AUTO_DRAFT/SH-QM-001_품질경영매뉴얼_Rev04_Word열람용.docx (+ 변경 로그 .md)
- 정식 본은 엑셀 매뉴얼 Rev.04. 이 Word 는 열람용 사본이며 승인·배포 흐름(수정완료/recheck)에 넣지 않는다.
- 엑셀의 그림·도형(로고·사진·프로세스 맵·조직도 도형)은 옮기지 않는다.
"""
import copy, glob, re, sys
from pathlib import Path
from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook

BASE = Path(__file__).resolve().parent.parent
XL = BASE / "01_ORIGINAL" / "SH-QM-001_품질경영매뉴얼_Rev04.xlsx"
SRC = sorted(glob.glob(str(BASE / "05_FINAL/RELEASED/SH-QM-001/Rev03_v2/*수정본15.docx")))[0]
OUT = BASE / "03_EDIT" / "AUTO_DRAFT" / "SH-QM-001_품질경영매뉴얼_Rev04_Word열람용.docx"
LOG = []


def log(s):
    LOG.append(s)


def norm(s):
    return re.sub(r"[^0-9a-z가-힣]+", "", (s or "").lower().replace("리더쉽", "리더십"))


# ------------------------------------------------------------------ 엑셀 → 블록
def sheet_rows(ws, skip_cols_ge=None):
    hdr = set()
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str) and "QUALITY MANAGEMENT SYSTEM MANUAL" in c.value:
                hdr.update(range(c.row, c.row + 4))
    out = []
    for row in ws.iter_rows():
        r = row[0].row
        if r in hdr:
            continue
        cells = []
        for c in row:
            v = c.value
            if not isinstance(v, str) or v.startswith("="):
                continue
            t = v.strip().replace("\r", "").replace("\n", " ")
            if not t or t.startswith("A4(297") or t == "SH-QM-001":
                continue
            if skip_cols_ge and c.column >= skip_cols_ge:
                continue
            cells.append((c.column, t))
        if cells:
            out.append((r, cells))
    return out


HEAD_RX = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+\S")
BUL_RX = re.compile(r"^[·ᆞ•]\s*")
TERM_RX = re.compile(r"[.다)\]:]\s*$")


def to_blocks(rows):
    blocks, i = [], 0
    last = None  # (row, col)
    while i < len(rows):
        r, cells = rows[i]
        if len(cells) >= 2:
            grp = []
            while i < len(rows) and len(rows[i][1]) >= 2 and (not grp or rows[i][0] - grp[-1][0] <= 1):
                grp.append(rows[i])
                i += 1
            hdr_cols = [c for c, _ in grp[0][1]]
            trs = []
            for rr, cs in grp:
                row_out = [""] * len(hdr_cols)
                for col, t in cs:
                    j = max([k for k, hc in enumerate(hdr_cols) if hc <= col] or [0])
                    row_out[j] = (row_out[j] + " " + t).strip()
                trs.append(row_out)
            blocks.append(("t", trs))
            last = None
            continue
        col, t = cells[0]
        i += 1
        if BUL_RX.match(t):
            blocks.append(("b", BUL_RX.sub("", t)))
            last = (r, col)
            continue
        m = HEAD_RX.match(t)
        if m and len(t) < 100 and not t.rstrip().endswith("다."):
            lvl = 1 if m.group(1).count(".") == 0 else 2
            blocks.append(("h", lvl, t))
            last = None
            continue
        if blocks and blocks[-1][0] == "p" and last and r == last[0] + 1 and col == last[1] \
                and len(blocks[-1][1]) >= 35 and not TERM_RX.search(blocks[-1][1]):
            blocks[-1] = ("p", blocks[-1][1] + " " + t)
        else:
            blocks.append(("p", t))
        last = (r, col)
    return blocks


# ------------------------------------------------------------------ Word 삽입 도구
class Ins:
    def __init__(self, doc, anchor, before=False):
        self.doc, self.cur, self.before = doc, anchor, before

    def _put(self, el):
        if self.before:
            self.cur.addprevious(el)
        else:
            self.cur.addnext(el)
            self.cur = el

    def par(self, text, style="Normal"):
        p = self.doc.add_paragraph(text, style=style)
        el = p._p
        el.getparent().remove(el)
        self._put(el)
        return el

    def h(self, lvl, text):
        return self.par(text, "QMS Section 1" if lvl == 1 else "QMS Section 2")

    def table(self, rows, widths=None, small=True):
        ncol = max(len(r) for r in rows)
        t = self.doc.add_table(rows=len(rows), cols=ncol)
        t.style = "Table Grid"
        for i, r in enumerate(rows):
            for j in range(ncol):
                cell = t.cell(i, j)
                cell.text = r[j] if j < len(r) else ""
                for p in cell.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(8 if small else 9)
                        if i == 0:
                            run.bold = True
                if i == 0:
                    tcPr = cell._tc.get_or_add_tcPr()
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:val"), "clear")
                    shd.set(qn("w:color"), "auto")
                    shd.set(qn("w:fill"), "E9EDF1")
                    tcPr.append(shd)
        if widths:
            for r in t.rows:
                for j, w in enumerate(widths):
                    if j < len(r.cells):
                        r.cells[j].width = Cm(w)
        el = t._tbl
        el.getparent().remove(el)
        self._put(el)
        return el

    def blocks(self, blocks):
        for b in blocks:
            if b[0] == "h":
                self.h(b[1] if b[1] == 1 else 2, b[2])
            elif b[0] == "p":
                self.par(b[1])
            elif b[0] == "b":
                self.par(b[1], "List Bullet")
            elif b[0] == "t":
                self.table(b[1])


def para_by_text(doc, text, style=None):
    for p in doc.paragraphs:
        if p.text.strip() == text and (style is None or p.style.name == style):
            return p
    raise KeyError(text)


def replace_in_runs(p, old, new):
    full = "".join(r.text for r in p.runs)
    if old not in full:
        return False
    pos = full.index(old)
    end = pos + len(old)
    cur, first = 0, True
    for r in p.runs:
        a, b = cur, cur + len(r.text)
        cur = b
        if b <= pos or a >= end:
            continue
        s, e = max(pos, a) - a, min(end, b) - a
        r.text = r.text[:s] + (new if first else "") + r.text[e:]
        first = False
    return True


def main():
    wb = load_workbook(XL)
    d = Document(SRC)
    paras = list(d.paragraphs)

    # ---------- 0. 개정번호·상태 (표지·문서정보·개정이력·머리글·바닥글)
    p0 = paras[0]
    assert replace_in_runs(p0, "Rev.03", "Rev.04")
    t_info = d.tables[0]
    for r in t_info.rows:
        cs = r.cells
        for i, c in enumerate(cs):
            tx = c.text.strip()
            if tx == "개정" and cs[i + 1].text.strip() == "Rev.03":
                replace_in_runs(cs[i + 1].paragraphs[0], "Rev.03", "Rev.04")
            if tx == "개정번호" and cs[i + 1].text.strip() == "Rev.03":
                replace_in_runs(cs[i + 1].paragraphs[0], "Rev.03", "Rev.04")
            if tx == "관리상태":
                replace_in_runs(cs[i + 1].paragraphs[0], cs[i + 1].text.strip(), "열람용 사본(정식 본: 엑셀 매뉴얼 Rev.04)")
    note = d.add_paragraph("이 Word 문서는 열람용 사본이다. 관리본(정식 본)은 엑셀 매뉴얼 SH-QM-001 Rev.04이며, 내용이 다르면 엑셀 매뉴얼을 따른다.", style="Normal")
    note._p.getparent().remove(note._p)
    t_info._tbl.addnext(note._p)
    t_hist = d.tables[1]
    last = t_hist.rows[-1]._tr
    new_tr = copy.deepcopy(last)
    last.addnext(new_tr)
    row = t_hist.rows[-1]
    vals = ["Rev.04", "2026-09-01",
            "품질경영매뉴얼 Rev.04 개정: 시트별 보완·회사 로고 최신화·조직도 개편 및 회사소개 반영 (Rev.03 기준, 시행·개정일 2026.09.01). "
            "엑셀 매뉴얼 Rev.04 내용에 맞춰 서문(회사소개)·1~3장·5.3 조직도·부록 O·P 추가 및 장·절 번호 정정",
            "선행품질팀 팀장", "열람용(정식 본: 엑셀 매뉴얼)"]
    for c, v in zip(row.cells, vals):
        ps = c.paragraphs
        for p in ps[1:]:
            p._p.getparent().remove(p._p)
        rs = ps[0].runs
        if rs:
            rs[0].text = v
            for r2 in rs[1:]:
                r2._r.getparent().remove(r2._r)
        else:
            ps[0].add_run(v)
    sec = d.sections[0]
    hdr_ps = [p for t in sec.header.tables for r in t.rows for c in r.cells for p in c.paragraphs]
    for p in hdr_ps:
        replace_in_runs(p, "Rev.03", "Rev.04")
        replace_in_runs(p, "승인완료", "열람용(정식 본: 엑셀 Rev.04)")
        replace_in_runs(p, "승인본", "열람용(정식 본: 엑셀 Rev.04)")
    # 바닥글(run 분할)
    for p in sec.footer.paragraphs:
        txt = "".join(r.text for r in p.runs)
        if "Rev.03" in txt:
            replace_in_runs(p, "Rev.03", "Rev.04")
    log("Rev.03→Rev.04: 표지·문서정보(개정, 개정번호)·머리글·바닥글, 관리상태=열람용 사본(정식 본: 엑셀 매뉴얼 Rev.04), 개정이력 Rev.04 행 추가")

    # ---------- 1. 서문 + 1장
    ws_pre = wb["02 서문_회사소개"]
    pre_blocks = to_blocks(sheet_rows(ws_pre))
    # 서문 내부 번호(1., 2.) 는 장 번호와 겹치므로 '서문 ' 접두
    fixed = []
    for b in pre_blocks:
        if b[0] == "h":
            fixed.append(("h", 2, "서문 " + b[2]))
        else:
            fixed.append(b)
    h_ch1 = para_by_text(d, "1. 목적", "QMS Section 1")
    ins = Ins(d, h_ch1._p, before=True)
    ins.h(1, "서문 (회사소개)")
    ins.blocks(fixed)
    ins.h(1, "1. 품질방침")
    ins.h(2, "1.1 품질목표")
    ins.table([["구분", "목표"], ["고객사 품질불량율", "100PPM"], ["수입검사 품질불량율", "100PPM"], ["공정불량율", "100PPM"]],
              widths=[7, 5], small=False)
    ins.h(2, "1.2 기록방침")
    ins.par("기록방침은 법정요구사항, 규제적요구사항, 조직요구사항 및 고객요구사항을 만족시켜야 한다. (7.5.3.2.1항 참조)")
    ins.h(2, "1.3 기업방침")
    ins.par("경영이념(기업방침)", "Normal")
    ins.par("우리는 새로운 제조공법과 부품생산기술을 발전, 축적하여 고객의 신뢰를 최고의 목표로 삼는 일등기업으로 성장한다.")
    ins.par("품질방침 표어: 고객 품질만족도 경쟁우위 확보, 경쟁력있는 품질관리 System 정착")
    ins.h(2, "1.4 상생윤리경영 가이드 라인")
    for s in [
        "1. 관련업체에 상납성 금융(선물)이나 향응을 제공하는 일, 또는 업체로부터 이러한 금품과 향응을 제공 받지 않는다.",
        "2. 나는 \"나=회사\"라는 생각으로 자신의 위치에서 항상 회사를 대표하는 자세로 임하며, 공과 사를 명확히 구분하여 업무를 수행한다.",
        "3. 직무와 관련하여 어떠한 경우에도 금품·향응을 받지 않으며. 주변으로부터 도덕성에 의심 받는 행동을 일체하지 않는다.",
        "4. 모든 업무는 공개된 장소에서 투명하게 처리하고. 업무관련인과 개인적으로 만나 논의하거나 청탁을 받지 않도록 한다.",
        "5. 본인은 깨끗한 거래문화와 함께 개인의 도덕적 위상을 높여 기업문화를 갖기 위해 노력한다.",
        "6. 이해관계자가 금융(현금, 상품권 등) 경제적이익 및 접대(식사, 술자리,골프, 공연, 오락 등)를 하지 않는다는 이유로 본인의 업무 지휘를 이용하여 "
        "이해 관계자에게 불이익을 주지 않는다.",
    ]:
        ins.par(s)
    ins.h(2, "1.5 매뉴얼의 목적")
    h_ch1._p.getparent().remove(h_ch1._p)  # 기존 '1. 목적' 제목 → 1.5 로 대체(본문 문단은 유지)
    log("서문(회사소개)·1장(품질방침 1.1~1.5) 추가: 기존 '1. 목적' 은 1.5 로 편입")

    # ---------- 2장
    h2 = para_by_text(d, "2. 적용범위", "QMS Section 1")
    removed = []
    nxt = h2._p.getnext()
    while nxt is not None and nxt.tag == qn("w:p") and Paragraph(nxt, d).style.name == "Normal":
        removed.append(Paragraph(nxt, d).text)
        n2 = nxt.getnext()
        nxt.getparent().remove(nxt)
        nxt = n2
    for t in removed:
        log("2장 Word 전용 문단 삭제(엑셀 2장으로 대체): " + t[:90])
    ws2 = wb["2.적용범위"]
    blocks2 = to_blocks(sheet_rows(ws2, skip_cols_ge=55))
    blocks2 = [b for b in blocks2 if not (b[0] == "h" and b[1] == 1)]  # 장 제목은 Word 의 기존 제목 사용
    ins = Ins(d, h2._p)
    for b in blocks2:
        if b[0] == "p" and b[1].startswith("*고객지정요구사항"):
            ins.par(b[1])
            ins.table([["완성차", "거래처", "CSR Revision no"],
                       ["현대자동차, 기아자동차",
                        "한온시스템 (Hanon Systems)\nFORVIA\n㈜고산 (KOHSAN)\n융진기업㈜ (YUNGJIN)", "없음"]],
                      widths=[5, 8, 3.5], small=False)
        else:
            ins.blocks([b])
    log("2장: 엑셀 2.1~2.7 로 대체")

    # ---------- 3장
    h3 = para_by_text(d, "3. 인용표준·용어 및 문서체계", "QMS Section 1")
    ws3 = wb["3.용어의정의"]
    blocks3 = to_blocks(sheet_rows(ws3))
    # 엑셀 3장 첫 제목('3. 용어의 정의')은 Word 장 제목이 대신한다
    blocks3 = [b for b in blocks3 if not (b[0] == "h" and b[1] == 1)]
    ins = Ins(d, h3._p)
    ins.blocks(blocks3)
    # Word '3.1 기준 문서' → 3.4, '3.2 문서 계층'(엑셀 3.3.1 과 동일 표) 삭제
    p31 = para_by_text(d, "3.1 기준 문서", "QMS Section 2")
    for r in p31.runs:
        if "3.1" in r.text:
            r.text = r.text.replace("3.1", "3.4")
    p32 = para_by_text(d, "3.2 문서 계층", "QMS Section 2")
    tbl = p32._p.getnext()
    assert tbl.tag == qn("w:tbl")
    t_el = Table(tbl, d)
    log("3장: Word '3.2 문서 계층' 표(%d행)는 엑셀 3.3.1 과 같은 내용이라 삭제(엑셀 3.3.1 로 대체)" % len(t_el.rows))
    tbl.getparent().remove(tbl)
    p32._p.getparent().remove(p32._p)
    log("3장: 엑셀 3.1~3.3 추가, Word '3.1 기준 문서' 는 3.4 로 번호 변경(내용 유지)")

    # ---------- 4. 장·절 번호 정정 (엑셀 제목 기준)
    RENAME = {
        "5.1.1 기업책임 및 윤리": "5.1.1.1 기업책임 및 윤리",
        "5.1.2 프로세스 효과성과 효율성": "5.1.1.2 프로세스 효과성과 효율성",
        "5.1.3 프로세스 책임자": "5.1.1.3 프로세스 책임자",
        "6.1.2 예방조치 및 비상계획": "6.1.2 예방조치(6.1.2.2) 및 비상계획(6.1.2.3)",
        "7.1.5.1 측정시스템 분석": "7.1.5.1.1 측정시스템 분석",
        "7.1.5.2 교정/검증 기록": "7.1.5.2.1 교정/검증 기록",
        "7.1.5.3 시험실 요구사항": "7.1.5.3 시험실 요구사항 (7.1.5.3.1 내부 시험실, 7.1.5.3.2 외부 시험실)",
        "8.2.3.1 제조타당성": "8.2.3 제조타당성",
        "8.5.1.6 생산 일정": "8.5.1.7 생산 일정",
        "8.5.1.5 생산 치공구 및 측정장비 관리": "8.5.1.6 생산 치공구 및 측정장비 관리",
        "8.5.1.4 예방보전 및 생산설비 관리": "8.5.1.5 예방보전 및 생산설비 관리 (전사적 생산 보전)",
        "9.1.1 제조공정의 모니터링 및 측정": "9.1.1.1 제조공정의 모니터링 및 측정",
        "9.2.2.3 제품 심사": "9.2.2.4 제품 심사",
        "9.2.2.2 제조공정 심사": "9.2.2.3 제조공정 심사",
        "9.2.2.1 QMS 내부심사": "9.2.2.2 QMS 내부심사",
        "9.2.2 내부심사 프로그램": "9.2.2 내부심사 프로그램 (9.2.2.1)",
        "조직 및 업무분장 관리": "5.3.1 조직 및 업무분장 관리",
    }
    ren = 0
    for p in d.paragraphs:
        t = p.text.strip()
        if t in RENAME and (p.style.name.startswith("QMS Section") or t == "조직 및 업무분장 관리"):
            new = RENAME[t]
            if p.runs:
                p.runs[0].text = new
                for r in p.runs[1:]:
                    r._r.getparent().remove(r._r)
                ren += 1
                log("번호·제목 정정: %s → %s" % (t, new))
    # ---------- 4b. 6.2 목표 표 수치 (사용자 확정: 고객사·수입검사·공정불량율 모두 100 PPM)
    for t in d.tables:
        if [c.text.strip() for c in t.rows[0].cells][:3] == ["지표", "목표", "주기"]:
            for r in t.rows[1:]:
                key, goal = r.cells[0].text.strip(), r.cells[1].text.strip()
                new = {("고객 PPM", "고객 목표 이하"): "100 PPM 이하 (고객사 품질불량율)",
                       ("공정불량률", "연간 목표 이하"): "100 PPM 이하",
                       ("협력사 PPM", "목표 이하"): "100 PPM 이하 (수입검사 품질불량율)"}.get((key, goal))
                if new:
                    set_text(r.cells[1].paragraphs[0], new)
                    log("6.2 목표 수치 정정(1.1 품질목표 기준, 사용자 확정 100/100/100 PPM): %s %s → %s" % (key, goal, new))
    # TOC 제목 정정
    # ---------- 5. 엑셀에만 있는 문단 삽입 (4~10장·부록)
    body_paras = [(p._p, norm(p.text)) for p in d.paragraphs]
    all_norm = "".join(n for _, n in body_paras) + "".join(
        norm(c.text) for t in d.tables for r in t.rows for c in r.cells)
    inserted = 0
    for sh in ["4.조직의상황", "5.리더쉽", "6.기획", "7.지원", "8.운영", "9.성과 평가", "10.개선", "11.부록"]:
        blocks = to_blocks(sheet_rows(wb[sh]))
        anchor = None
        ptr = 0
        for b in blocks:
            if b[0] == "t":
                first = norm(" ".join(b[1][0]))
                if first and first not in all_norm and sh == "11.부록" and anchor is not None:
                    ins = Ins(d, anchor)
                    ins.table(b[1], small=False)
                    anchor = ins.cur
                    log("추가(11.부록): 엑셀 표 '%s' (%d행)" % (" | ".join(b[1][0])[:60], len(b[1])))
                    all_norm += first
                    continue
                if first and first not in all_norm:
                    log("[미반영·표] %s: 엑셀 표(첫 행 '%s') 가 Word 에 없음" % (sh, " | ".join(b[1][0])[:60]))
                continue
            text = b[2] if b[0] == "h" else b[1]
            n = norm(text)
            if not n:
                continue
            if n in all_norm:
                # 앵커: 이 텍스트를 포함하는 Word 본문 문단(진행 위치 이후 우선)
                found = None
                for k in list(range(ptr, len(body_paras))) + list(range(0, ptr)):
                    if n in body_paras[k][1]:
                        found = k
                        break
                if found is not None:
                    anchor, ptr = body_paras[found][0], found
                continue
            text_fix = text.replace("(기존 Excel 매뉴얼 PROCESS MAP 기준)", "(PROCESS MAP 기준)")
            if text_fix != text and b[0] == "p":
                b = ("p", text_fix)
                text = text_fix
            if "시트 참조" in text or "기존 Excel 매뉴얼" in text:
                log("[제외·엑셀 전용 문구] %s: %s" % (sh, text[:70]))
                continue
            if anchor is None:
                log("[미반영·앵커없음] %s: %s" % (sh, text[:60]))
                continue
            ins = Ins(d, anchor)
            ins.blocks([b])
            anchor = ins.cur
            body_paras.insert(ptr + 1, (anchor, n))
            ptr += 1
            all_norm += n
            inserted += 1
            log("추가(%s): %s" % (sh, text[:80]))
    log("4~10장·부록: 엑셀에만 있던 문단 %d개 추가" % inserted)

    # ---------- 6. 5.3 조직도(26년) 담당자 표
    ws_o = wb["03 조직도(26년)"]
    org_rows = build_org(ws_o)
    h6 = para_by_text(d, "6. 기획", "QMS Section 1")
    ins = Ins(d, h6._p, before=True)
    ins.h(2, "5.3.2 조직도 및 담당자별 업무 (엑셀 Rev.04 '조직도(26년)' 기준)")
    ins.table(org_rows, widths=[2.2, 3.0, 2.6, 2.6, 6.8], small=False)
    log("5.3.2: 엑셀 조직도(26년) 담당자 표 추가(%d행, 성명 포함)" % (len(org_rows) - 1))

    # ---------- 7. 부록 O, P (표)
    last_p = d.paragraphs[-1]._p
    ins = Ins(d, last_p)
    ins.h(1, "부록 O. IATF 16949:2016 대비 QMS 문서체계 매트릭스")
    mrows = matrix_rows(wb["05 QMS MATRIX"])
    ins.table(mrows, widths=[2.4, 1.6, 5.2, 3.0, 2.8, 2.0], small=True)
    log("부록 O: 엑셀 05 QMS MATRIX 표(%d행)" % len(mrows))
    # 부록 P 는 열이 많아 가로 구역
    sec_new = d.add_section(WD_SECTION.NEW_PAGE)
    sec_new.orientation = WD_ORIENT.LANDSCAPE
    sec_new.page_width, sec_new.page_height = sec_new.page_height, sec_new.page_width
    sec_new.left_margin = sec_new.right_margin = Cm(1.2)
    pH = d.add_paragraph("부록 P. IATF 16949:2016 요건 연관표", style="QMS Section 1")
    prow = process_rows(wb["06 요건연관표"])
    t = d.add_table(rows=len(prow), cols=len(prow[0]))
    t.style = "Table Grid"
    for i, r in enumerate(prow):
        for j, v in enumerate(r):
            c = t.cell(i, j)
            c.text = v
            for p in c.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(6.5)
                    run.bold = i == 0
            if i == 0:
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), "E9EDF1")
                c._tc.get_or_add_tcPr().append(shd)
    log("부록 P: 엑셀 06 요건연관표(%d행×%d열, 가로 구역)" % (len(prow), len(prow[0])))

    # ---------- 8. 목차 제목
    toc = [p for p in d.paragraphs if re.match(r"^\d{1,2}\. .*\t\d+$|^부록 [A-N]\. .*\t\d+$", p.text)]
    for p in toc:
        if p.text.startswith("1. 목적"):
            set_text(p, "서문 (회사소개)\t3")
            q = copy.deepcopy(p._p)
            p._p.addnext(q)
            set_text(Paragraph(q, d), "1. 품질방침\t4")
            log("목차: '1. 목적' → '서문 (회사소개)', '1. 품질방침' (쪽수는 임시값 — PC 에서 PDF 로 확인)")
    last_toc = [p for p in d.paragraphs if p.text.startswith("부록 N.")][0]
    for s in ("부록 P. IATF 16949:2016 요건 연관표\t37", "부록 O. IATF 16949:2016 대비 QMS 문서체계 매트릭스\t37"):
        q = copy.deepcopy(last_toc._p)
        last_toc._p.addnext(q)
        set_text(Paragraph(q, d), s)
    log("목차: 부록 O·P 줄 추가 (쪽수 임시값)")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    d.save(OUT)
    (OUT.parent / (OUT.stem + "_변경로그.md")).write_text("# 변경 로그\n\n" + "\n".join("- " + s for s in LOG) + "\n", encoding="utf-8")
    print("saved", OUT)
    print(len(LOG), "log lines")


def set_text(p, text):
    if p.runs:
        p.runs[0].text = text
        for r in p.runs[1:]:
            r._r.getparent().remove(r._r)
    else:
        p.add_run(text)


def build_org(ws):
    """조직도(26년) 시트 → [구분, 부서, 직책, 성명, 직무] 표 (셀 위치 기반 파싱)."""
    cells = {}
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str) and c.value.strip():
                cells[(c.row, c.column)] = " ".join(c.value.replace("\r", "").split("\n")).strip()
                cells[(c.row, c.column)] = re.sub(r"\s+", " ", cells[(c.row, c.column)]).replace("＊", "· ").replace("* ", "· ")
    rows = [["구분", "부서", "직책", "성명", "직무"]]
    rows.append(["경영진", "CEO", "대표이사(CEO)", cells.get((9, 14), ""), ""])
    rows.append(["경영진", "CFO", "CFO", cells.get((9, 5), ""), ""])

    def unit(header_row, col0, col1, row_end, label, kind):
        entries = []
        for (r, col), v in sorted(cells.items()):
            if header_row < r < row_end and col0 <= col <= col1:
                entries.append((r, col, v))
        out, last = [], None
        i = 0
        ents = sorted(entries)
        byrow = {}
        for r, col, v in ents:
            byrow.setdefault(r, []).append((col, v))
        for r in sorted(byrow):
            cs = sorted(byrow[r])
            lab = cs[0][1]
            val = cs[1][1] if len(cs) > 1 else ""
            if lab == "직무":
                if last is not None:
                    last[4] = val
            else:
                last = [kind, label, lab, val, ""]
                out.append(last)
        return out

    heads1 = [(5, "경영관리본부", 5, 9), (10, "영업 관리본부", 10, 13), (14, "생산본부", 14, 19),
              (20, "연구소 / 개발본부", 20, 23), (24, "품질경영본부", 24, 27), (28, "선행품질팀", 28, 33)]
    for col0, name, c0, c1 in heads1:
        rows += unit(16, c0, c1, 27 if name != "선행품질팀" else 999, name, "본부" if name != "선행품질팀" else "팀(독립)")
    heads2 = [(12, "생산관리팀", 12, 15), (16, "생산팀", 16, 19), (20, "개발팀", 20, 23), (24, "양산품질팀", 24, 27)]
    for col0, name, c0, c1 in heads2:
        rows += unit(27, c0, c1, 999, name, "팀")
    # 경영관리본부 하단(행 25~27)은 위 unit 에서 header_row=16, row_end=27 로 처리됨. 경영관리 팀원 직무(F27)는 별도:
    for r in rows:
        r[:] = [x.strip() for x in r]
    # 경영관리본부 팀원 직무(F27) 보정
    for r in rows:
        if r[1] == "경영관리본부" and r[2] == "팀원" and not r[4]:
            r[4] = cells.get((27, 6), "")
    return rows


def matrix_rows(ws):
    rows = [["구분", "항목", "요구사항 내용", "Process", "지침서", "비고"]]
    cols = {"B": 2, "C": 3, "H": 8, "AF": 32, "AY": 51, "BC": 55}
    from openpyxl.utils import column_index_from_string as ci
    for r in range(13, ws.max_row + 1):
        vals = []
        any_ = False
        for k in ("B", "C", "H", "AF", "AY", "BC"):
            v = ws.cell(r, ci(k)).value
            v = re.sub(r"\s+", " ", v).strip() if isinstance(v, str) and not v.startswith("=") else ""
            vals.append(v)
            any_ = any_ or bool(v)
        if any_ and not any("A4(297" in x for x in vals):
            rows.append(vals)
    return rows


def process_rows(ws):
    def txt(v):
        if v is None or (isinstance(v, str) and v.startswith("=")):
            return ""
        return re.sub(r"\s+", " ", str(v)).strip()
    hdr_cols = [c.column for c in ws[10] if c.value is not None and txt(c.value)]
    rows = [[txt(ws.cell(10, c).value) for c in hdr_cols]]
    for r in range(11, 30):
        vals = [txt(ws.cell(r, c).value) for c in hdr_cols]
        if any(vals):
            rows.append(vals)
    return rows


if __name__ == "__main__":
    main()
