import sys, copy
import docx
from docx.oxml.ns import qn
src, out = sys.argv[1], sys.argv[2]
d = docx.Document(src)
B = list(d.element.body.iterchildren())
W = qn('w:r')

def set_text(p_el, text):
    runs = p_el.findall(W)
    if not runs:
        r = copy.deepcopy(B[37].findall(W)[0]); p_el.append(r); runs = [r]
    for r in runs[1:]: p_el.remove(r)
    r = runs[0]
    for ch in list(r):
        if ch.tag != qn('w:rPr'): r.remove(ch)
    t = r.makeelement(qn('w:t'), {}); t.text = text; t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve'); r.append(t)
    return p_el

def clone(tpl, text=None):
    e = copy.deepcopy(tpl)
    if text is not None: set_text(e, text)
    return e

def insert_after(anchor, elems):
    for e in elems:
        anchor.addnext(e); anchor = e
    return anchor

def cell_set(tc, text):
    ps = tc.findall(qn('w:p'))
    for p in ps[1:]: tc.remove(p)
    set_text(ps[0], text)

def rows(tbl): return tbl.findall(qn('w:tr'))
def fill_row(tr, vals):
    for tc, v in zip(tr.findall(qn('w:tc')), vals): cell_set(tc, v)
def add_rows(tbl, data, tpl_idx=-1):
    tpl = rows(tbl)[tpl_idx]
    for vals in data:
        tr = copy.deepcopy(tpl); fill_row(tr, vals); tbl.append(tr)

PB, TITLE, SPACER, HEAD, BUL, NUM, SIGN = B[29], B[30], B[32], B[33], B[37], B[64], B[44]

# --- 목차: 고정 쪽번호 제거(보완으로 쪽이 바뀌므로), 9종→10종, 양식 10·부록 추가
for i in range(3, 29):
    p = B[i]
    for r in p.findall(W):
        if r.find(qn('w:tab')) is not None: p.remove(r)
set_text(B[1], '단가조정·VA/VE·발주·클레임·이원화·계약검토·4M 변경 등 실무 표준 서식 10종')
set_text(B[2], '목차 (표준 서식 10종 + 부록)')
insert_after(B[28], [clone(B[26], '양식 10. 협력사 4M 변경 신청 및 승인서'), clone(B[27], '1. 변경 내용 (현행 vs 변경)'),
                     clone(B[27], '2. 검증 및 승인 절차'), clone(B[27], '3. 검토 결과'),
                     clone(B[26], '부록. 양식 보완 내역 및 개정 이력')])

# --- 양식 1
insert_after(B[43], [clone(B[41], '[ ] 연동 대상 확인: 주요 원재료 해당 여부(하도급대금의 10% 이상) 및 약정한 조정 요건(변동률 기준) 충족 여부 (구매 서식 2.원자재_환율_연동표 산출 결과 첨부)')])
# --- 양식 2
insert_after(B[58], [clone(BUL, '고객 승인 및 변경 신고: 설계·소재·공법·조달처 변경 시 고객사 사전 통보·승인 및 PPAP/ISIR 재제출 대상 여부 [대상 / 비대상] (양식 10 4M 변경 신청서 연계)'),
                     clone(BUL, '관련 문서 개정: PFMEA·관리계획서(Control Plan)·검사기준서 개정 필요 여부 [필요 / 불필요]')])
# --- 양식 3
insert_after(B[66], [clone(NUM, '자료 반환·파기: 견적 종료 또는 미선정 시 수령한 도면·사양서 등 일체의 자료를 반환하거나 파기하고, 그 결과를 서면으로 통보합니다.'),
                     clone(NUM, '유효기간 및 손해배상: 본 확약은 확약일로부터 [___]년간 유효하며, 위반으로 발생한 손해는 당사가 배상합니다.')])
# --- 양식 4
add_rows(B[73], [['합계 (VAT 별도)', '', '[______]', '[__________ 원]', '']])
insert_after(B[76], [clone(BUL, '4M 변경 사전 승인: 공정·설비·원자재·작업자(4M), 생산장소 및 하위 협력사 변경 시 사전에 서면 승인을 받아야 합니다 (양식 10).'),
                     clone(BUL, '검사성적서 및 LOT 식별: 납품 시 출하 검사성적서를 첨부하고 포장 단위에 품번·수량·LOT 번호를 표기하여 추적이 가능하도록 합니다.'),
                     clone(BUL, '포장·운송 기준: [포장 사양 / 용기 / 적재 단위 기재]'),
                     clone(BUL, '서면 기재사항: 하도급 거래에 해당하는 경우 하도급대금·지급방법·지급기일·검사 방법 및 시기 등 법정 기재사항을 빠짐없이 기재합니다.')])
# --- 양식 5
insert_after(B[85], [clone(BUL, '고객 영향 여부: [고객사 라인 영향 / 필드 클레임 / 해당 없음] 및 동일 LOT 출하 이력 [출하처·수량]')])
add_rows(B[87], [['임시·영구 대책 적용 (D5~D6)', '대책 적용 LOT·일자 및 효과 검증 결과 제출', '[___]일 이내'],
                 ['재발방지 및 수평전개 (D7)', 'PFMEA·관리계획서·작업표준 개정, 유사 품목·공정 수평전개 결과 제출', '[___]일 이내'],
                 ['종결 및 비용 정산 (D8)', '8D 종결 승인, 선별비·라인정지·긴급물류비 등 손실 비용 정산 협의', '[___]일 이내']])
insert_after(B[88], [clone(BUL, '회신 관리: 발행 내용과 봉쇄·8D 회신 일자는 구매 서식 12.SCAR_클레임_관리대장에 기록합니다.')])
# --- 양식 6
insert_after(B[98], [clone(NUM, '감액 근거: 본 단가 변경은 [VA/VE 제안 / 물량 증가 / 원자재 가격 하락 / 기타] 근거에 따라 양 당사자가 자율적으로 합의한 것이며, 산출 근거 자료를 첨부합니다.'),
                     clone(NUM, '소급 적용 금지: 합의일 이전에 납품(검수)된 물량에는 변경 단가를 소급 적용하지 않습니다.')])
# --- 양식 7
add_rows(B[106], [['협력사 품질 불량률 (PPM)', '', '', '', ''], ['미납·납기지연 (건)', '', '', '', ''], ['단일공급 품목 / 이원화 진행 (건)', '', '', '', '']])
# --- 양식 8
insert_after(B[120], [clone(BUL, '리스크 평가 점수: 발생 가능성 [1~5] × 영향도 [1~5] = [___]점 / 등급 [높음·중간·낮음] (등급 구간은 사내 기준에 따름)')])
add_rows(B[122], [['재무 안정성 (신용등급 등)', '', '', ''], ['물류 거리·운송 리드타임', '', '', ''], ['고객 승인 필요 여부 (4M/PPAP)', '', '', '']])
# --- 양식 9
add_rows(B[131], [['6. 고객 요구사항 전달', '고객 특정 요구사항(CSR)·특별특성·4M 변경 사전 승인 의무의 하위 협력사 전달 여부', '[ ] 확인', ''],
                  ['7. 하도급법 준수', '서면 발급, 부당 감액·반품 금지, 기술자료 요구 시 서면 요청 절차', '[ ] 확인', ''],
                  ['8. 해지·분쟁 해결', '해지 사유·통지 기간, 해지 시 재고·금형 처리, 관할 법원 또는 중재', '[ ] 확인', ''],
                  ['9. 보험·제조물책임', '제조물책임(PL) 보험 가입·보상 한도, 리콜 비용 분담', '[ ] 확인', ''],
                  ['10. ESG·원산지', '분쟁광물·인권·환경 준수 확약, 원산지 증빙 제출 의무', '[ ] 확인', '']])

# --- 양식 10 (신규) + 부록
info = copy.deepcopy(B[116])
fill_row(rows(info)[1], ['신청번호', '[4M-2026-____]', '신청일자', '2026년 ___월 ___일'])
fill_row(rows(info)[2], ['신청 협력사', '[협력사명 / 담당자]', '대상 품번/품명', '[품번 / 품명]'])
fill_row(rows(info)[3], ['변경 구분', '[Man / Machine / Material / Method / 생산장소 / 공급원]', '적용 예정일', '2026년 ___월 ___일'])
cmp_ = copy.deepcopy(B[50])
fill_row(rows(cmp_)[0], ['구분', '현행', '변경', '비고'])
for tr, lab in zip(rows(cmp_)[1:], ['변경 대상 (설비·자재·공정 등)', '변경 내용 상세', '변경 사유', '품질 영향 검토 결과']): fill_row(tr, [lab, '', '', ''])
f10 = [clone(PB), clone(TITLE, '양식 10. 협력사 4M 변경 신청 및 승인서'), info, clone(SPACER),
       clone(HEAD, '1. 변경 내용 (현행 vs 변경)'), cmp_, clone(SPACER),
       clone(HEAD, '2. 검증 및 승인 절차'),
       clone(BUL, '고객 통보·승인: [필요 / 불필요] (필요 시 고객 승인일 ____-__-__ 확인 전 적용 금지)'),
       clone(BUL, 'PPAP/ISIR 제출: [대상 / 비대상] (제출 레벨 ___ / 제출일 ____-__-__)'),
       clone(BUL, '관련 문서 개정: [PFMEA / 관리계획서 / 작업표준서 / 검사기준서] 개정 여부'),
       clone(BUL, '초기유동관리: 기간 [______] 또는 수량 [____ EA], 강화 검사 항목 [__________]'),
       clone(BUL, '변경 전·후 재고 처리 및 LOT 구분: [변경 전 재고 소진 / 격리 / 폐기], 첫 적용 LOT 번호 [__________]'),
       clone(HEAD, '3. 검토 결과'),
       clone(BUL, '구매팀 의견: [승인 / 조건부 승인 / 반려]  사유: [______________________]'),
       clone(BUL, '접수·진행 현황은 구매 서식 13.4M변경_관리대장에 기록합니다.'),
       clone(SIGN, '신청 (협력사 대표): ____________ (인)  |  구매팀 검토: ____________ (인)  |  품질팀 확인: ____________ (인)  |  승인: ____________ (인)')]
chg = copy.deepcopy(B[87])
for tr in rows(chg)[2:]: chg.remove(tr)
fill_row(rows(chg)[0], ['양식', '보완 내용', '연계 엑셀 시트'])
tpl = rows(chg)[1]; chg.remove(tpl)
for vals in [
    ['공통', '목차 고정 쪽번호 삭제(쪽 변동), 서식 수 10종으로 정정, 부록(보완 내역·개정 이력) 추가', '0.표지_사용안내'],
    ['양식 1', '연동 대상(주요 원재료 10% 이상·약정 조정 요건) 확인 항목 추가', '2.원자재_환율_연동표'],
    ['양식 2', '고객 승인·PPAP 재제출 여부, PFMEA·관리계획서 개정 여부 항목 추가', '1.CR_VAVE_관리대장'],
    ['양식 3', '자료 반환·파기, 유효기간·손해배상 조항 추가', '5.견적비교표_CBD'],
    ['양식 4', '품목 합계 행, 4M 변경 사전 승인·성적서/LOT 식별·포장·하도급 서면 기재사항 추가', '6.발주_납기_미납관리'],
    ['양식 5', '고객 영향 항목, 8D 단계(D5~D8) 회신 요구 행, 회신 관리 기록 추가', '12.SCAR_클레임_관리대장(신규)'],
    ['양식 6', '감액 근거·소급 적용 금지 조항 추가', '1.CR_VAVE_관리대장'],
    ['양식 7', '불량률(PPM)·미납 건수·단일공급 품목 지표 행 추가', '8.월간_원가절감_종합'],
    ['양식 8', '리스크 평가 점수 항목, 재무·물류·고객 승인 비교 행 추가', '3.공급망_납기리스크'],
    ['양식 9', '점검 영역 6~10(CSR 전달·하도급법·해지·PL·ESG) 추가', '7.금형_설비_자산대장, 11.ESG_원산지_점검표'],
    ['양식 10', '협력사 4M 변경 신청 및 승인서 신설', '13.4M변경_관리대장(신규)']]:
    tr = copy.deepcopy(tpl); fill_row(tr, vals); chg.append(tr)
hist = copy.deepcopy(B[95])
fill_row(rows(hist)[0], ['개정 내용', '일자', 'Rev', '작성', '승인'])
fill_row(rows(hist)[1], ['보완 초안 작성(양식 1~9 보완, 양식 10·부록 신설) - 미승인', '2026-12-15', '[미지정]', '', ''])
fill_row(rows(hist)[2], ['', '', '', '', ''])
app = [clone(PB), clone(TITLE, '부록. 양식 보완 내역 및 개정 이력'), clone(HEAD, '1. 이번 보완 내역 (2026-12-15)'), chg, clone(SPACER),
       clone(HEAD, '2. 개정 이력'), hist, clone(SPACER),
       clone(BUL, '문서번호·Rev·승인자·승인일은 사내 문서관리 기준에 따라 담당자가 기재합니다 (임의 기재 금지).'),
       clone(BUL, '법규 관련 문구(하도급법·납품대금 연동제 등)는 사용 전 최신 개정 내용을 법무 담당이 확인합니다.')]
insert_after(B[135], f10 + app)
d.save(out); print('saved', out)
# 복제로 생긴 중복 w14:paraId 정리
W14 = '{http://schemas.microsoft.com/office/word/2010/wordml}'
seen = set()
for el in d.element.body.iter():
    pid = el.get(W14 + 'paraId')
    if pid is None: continue
    if pid in seen:
        del el.attrib[W14 + 'paraId']
        if el.get(W14 + 'textId') is not None: del el.attrib[W14 + 'textId']
    else: seen.add(pid)
d.save(out); print('dedup ok')
