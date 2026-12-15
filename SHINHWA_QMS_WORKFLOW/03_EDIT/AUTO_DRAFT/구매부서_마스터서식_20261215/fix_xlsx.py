import sys, datetime
from copy import copy
import openpyxl
from openpyxl.utils import get_column_letter as L, column_index_from_string as CI
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side

src, out = sys.argv[1], sys.argv[2]
wb = openpyxl.load_workbook(src)
RED = PatternFill('solid', fgColor='FEE2E2'); YEL = PatternFill('solid', fgColor='FEF3C7'); GRN = PatternFill('solid', fgColor='DCFCE7')
DATE = 'yyyy-mm-dd'

def cp(dst, srcc):
    dst.font = copy(srcc.font); dst.fill = copy(srcc.fill); dst.border = copy(srcc.border)
    dst.alignment = copy(srcc.alignment); dst.number_format = srcc.number_format

def widen_merge(ws, last):
    for rng in list(ws.merged_cells.ranges):
        if rng.min_row in (1, 2) and rng.min_row == rng.max_row:
            ws.unmerge_cells(str(rng))
            ws.merge_cells(start_row=rng.min_row, start_column=1, end_row=rng.min_row, end_column=last)

def add_col(ws, header, width, f=None, fmt=None, auto=False, rows=range(5, 16), total=None):
    c = ws.max_column + 1 if ws.cell(4, ws.max_column).value else ws.max_column
    # find last header col
    c = max(i for i in range(1, ws.max_column + 1) if ws.cell(4, i).value) + 1
    ref_in = 1; ref_auto = next((i for i in range(1, c) if '[자동]' in str(ws.cell(4, i).value)), 1)
    cp(ws.cell(4, c), ws.cell(4, c - 1)); ws.cell(4, c).value = header
    for r in rows:
        cell = ws.cell(r, c); cp(cell, ws.cell(r, ref_auto if auto else ref_in))
        if fmt: cell.number_format = fmt
        if f: cell.value = f(r)
    if total:
        tr = rows[-1] + 1; cp(ws.cell(tr, c), ws.cell(tr, c - 1)); ws.cell(tr, c).value = total
    ws.column_dimensions[L(c)].width = width
    widen_merge(ws, c)
    return L(c)

def dv_list(ws, rng, items):
    dv = DataValidation(type='list', formula1='"' + ','.join(items) + '"', allow_blank=True); ws.add_data_validation(dv); dv.add(rng)

def cf(ws, rng, formula, fill):
    ws.conditional_formatting.add(rng, FormulaRule(formula=[formula], fill=fill))

def to_date(ws, cols, rows=range(5, 16)):
    for col in cols:
        for r in rows:
            c = ws[f'{col}{r}']; c.number_format = DATE
            if isinstance(c.value, str):
                try: c.value = datetime.datetime.strptime(c.value.strip(), '%Y-%m-%d')
                except ValueError: pass

def guide(ws, text):
    ws['A2'].value = text

# 1. CR/VAVE
ws = wb['1.CR_VAVE_관리대장']
add_col(ws, '적용개시일', 13, fmt=DATE, total=None)
add_col(ws, '담당자', 12)
ws['H16'] = '=IFERROR(J16/SUMPRODUCT(F5:F15,I5:I15),"")'; ws['H16'].number_format = '0.0%'
cf(ws, 'H5:H15', 'AND(ISNUMBER(H5),H5<0)', RED)
guide(ws, '사용방법: 흰색 셀에 과제 내용을 입력하면 [자동] 열의 절감률과 연간절감액이 자동 계산됩니다. 합계행 절감률은 물량 가중 평균입니다. 절감률이 음수(단가 인상)이면 빨간색으로 표시됩니다. 5행은 작성 예시이므로 확인 후 삭제하거나 덮어쓰세요.')

# 2. 원자재/환율
ws = wb['2.원자재_환율_연동표']
add_col(ws, '연동 임계치(%)\n(약정값)', 14, fmt='0.0%')
ws['I5'] = 0.05
add_col(ws, '단가 조정액(원)[자동]', 16, f=lambda r: f'=IF(A{r}="","",H{r}-G{r})', fmt='#,##0', auto=True)
add_col(ws, '연동 판정[자동]', 14, f=lambda r: f'=IF(A{r}="","",IF(I{r}="","임계치 입력",IF(ABS(E{r})>=I{r},"연동대상","미대상")))', auto=True)
cf(ws, 'K5:K15', 'K5="연동대상"', YEL)
guide(ws, '사용방법: 기준·현재 시세와 원가비중, 기존 부품단가, 약정서상 연동 임계치(변동률 기준)를 입력하면 변동률·조정 후 예상 단가·조정액·연동 대상 여부가 자동 산출됩니다. 5행 임계치 5%는 예시값이며 실제 약정 비율로 바꾸어 입력하세요.')

# 3. 공급망
ws = wb['3.공급망_납기리스크']
add_col(ws, '현재고(EA)', 12, fmt='#,##0')
add_col(ws, '일평균 소요(EA)', 13, fmt='#,##0')
add_col(ws, '재고일수(일)[자동]', 14, f=lambda r: f'=IF(OR(H{r}="",I{r}="",I{r}=0),"",H{r}/I{r})', fmt='0.0', auto=True)
add_col(ws, '재고판정[자동]', 14, f=lambda r: f'=IF(OR(J{r}="",E{r}=""),"",IF(J{r}<E{r},"안전재고 미달","정상"))', auto=True)
add_col(ws, '담당자', 11)
add_col(ws, '조치 완료예정일', 14, fmt=DATE)
cf(ws, 'K5:K15', 'K5="안전재고 미달"', RED); cf(ws, 'D5:D15', 'D5="높음"', RED); cf(ws, 'D5:D15', 'D5="중간"', YEL)
cf(ws, 'N5:N15', 'AND(ISNUMBER(N5),N5<TODAY(),G5<>"완료")', RED)
guide(ws, '사용방법: 핵심 부품의 리스크 수준·안전재고(일)·현재고·일평균 소요량을 입력하면 재고일수와 안전재고 미달 여부가 자동 판정됩니다. 완료예정일이 지났는데 완료되지 않은 조치는 빨간색으로 표시됩니다.')

# 4. 협력사 평가
ws = wb['4.협력사_평가표']
add_col(ws, '평가일', 12, fmt=DATE)
add_col(ws, '평가자', 11)
dv = DataValidation(type='decimal', operator='between', formula1='0', formula2='100', allow_blank=True,
                    error='0~100 사이 점수를 입력하세요.', showErrorMessage=True); ws.add_data_validation(dv); dv.add('C5:F15')
cf(ws, 'H5:H15', 'H5="C"', RED); cf(ws, 'I5:I15', 'I5="대상"', YEL)
guide(ws, '사용방법: 흰색 셀에 항목별 점수(0~100점, 범위 밖 입력 불가)를 입력하면 가중치(품질35%·원가30%·납기20%·기술/ESG15%) 적용 총점과 등급(S≥90, A≥80, B≥70, C<70)이 자동 산출됩니다. 75점 미만은 재평가 대상입니다. 사내 공급자 평가 기준(SH-FM-365·366)과 등급 기준이 다르면 사내 기준을 우선합니다.')

# 5. 견적비교 CBD: 같은 부품끼리 최저가 비교 (기존 수식은 전체 행 최저가와 비교하는 오류)
ws = wb['5.견적비교표_CBD']
mn = lambda r: f'_xlfn.AGGREGATE(15,6,$H$5:$H$15/($A$5:$A$15=A{r}),1)'
for r in range(5, 16):
    ws[f'I{r}'] = f'=IF(OR(A{r}="",B{r}=""),"",IFERROR((H{r}-{mn(r)})/{mn(r)},0))'
add_col(ws, '최저가 여부[자동]', 13, f=lambda r: f'=IF(OR(A{r}="",B{r}=""),"",IF(H{r}={mn(r)},"최저가",""))', auto=True)
add_col(ws, '선정 사유/비고', 26)
cf(ws, 'K5:K15', 'K5="최저가"', GRN)
guide(ws, '사용방법: 업체별 행마다 부품명/품번(A열)을 같게 입력하고 원가 항목을 입력하면 견적합계와 "같은 부품" 안에서의 최저가 대비 편차가 자동 계산됩니다(다른 부품과는 비교하지 않음). 최저가 업체는 초록색으로 표시됩니다.')

# 6. 발주/미납
ws = wb['6.발주_납기_미납관리']
to_date(ws, ['D', 'E'])
add_col(ws, '지연일수(일)[자동]', 13, f=lambda r: f'=IF(OR(A{r}="",D{r}=""),"",IF(AND(H{r}>0,TODAY()>D{r}),TODAY()-D{r},IF(E{r}="",0,MAX(0,E{r}-D{r}))))', fmt='0', auto=True)
add_col(ws, '납기판정[자동]', 12, f=lambda r: f'=IF(K{r}="","",IF(K{r}>0,"지연","정상"))', auto=True)
add_col(ws, '담당자', 11)
cf(ws, 'L5:L15', 'L5="지연"', RED)
guide(ws, '사용방법: 발주수량·입고수량·납기요청일·실제입고일(마지막 입고일)을 입력하면 미납잔량, 입고율, 지연일수(미납이면 오늘 기준), 납기 지연 여부가 자동 계산됩니다.')

# 7. 금형
ws = wb['7.금형_설비_자산대장']
add_col(ws, '최근 점검일', 12, fmt=DATE)
add_col(ws, '차기 점검예정일', 14, fmt=DATE)
add_col(ws, '수명경보[자동]\n(잔여 20% 이하)', 15, f=lambda r: f'=IF(OR(A{r}="",H{r}=""),"",IF(H{r}<=0,"보증초과",IF(H{r}<=0.2,"교체검토","정상")))', auto=True)
add_col(ws, '자산 실사일', 12, fmt=DATE)
cf(ws, 'L5:L15', 'L5="보증초과"', RED); cf(ws, 'L5:L15', 'L5="교체검토"', YEL)
cf(ws, 'K5:K15', 'AND(ISNUMBER(K5),K5<TODAY())', RED)
guide(ws, '사용방법: 금형별 보증 쇼트수와 누적 쇼트수를 입력하면 잔여 수명률과 수명경보(잔여 20% 이하 교체검토, 0 이하 보증초과)가 자동 표시됩니다. 경보 기준 20%는 기본값이므로 사내 기준에 맞게 수식을 조정하세요. 차기 점검예정일이 지나면 빨간색으로 표시됩니다.')

# 8. 월간 CR
ws = wb['8.월간_원가절감_종합']
add_col(ws, '누적 목표(원)[자동]', 16, f=lambda r: f'=IF(B{r}="","",SUM($B$5:B{r}))', fmt='#,##0', auto=True, rows=range(5, 17))
add_col(ws, '누적 실적(원)[자동]', 16, f=lambda r: f'=IF(B{r}="","",SUM($C$5:C{r}))', fmt='#,##0', auto=True, rows=range(5, 17))
add_col(ws, '누적 달성률(%)[자동]', 15, f=lambda r: f'=IF(B{r}="","",IFERROR(H{r}/G{r},0))', fmt='0.0%', auto=True, rows=range(5, 17))
for c in 'GHI':
    ws[f'{c}17'] = None; cp(ws[f'{c}17'], ws['E17'])
cf(ws, 'D5:D17', 'AND(ISNUMBER(D5),D5<1)', YEL)
guide(ws, '사용방법: 월별 목표액과 실적액을 입력하면 월 달성률·차이와 누적 목표·실적·누적 달성률이 자동 계산됩니다. 달성률 100% 미만은 노란색으로 표시됩니다.')

# 9. APQP
ws = wb['9.APQP_ISIR_일정관리']
to_date(ws, ['E', 'F', 'G', 'H'])
add_col(ws, 'PPAP 제출레벨', 12)
dv_list(ws, 'K5:K15', ['Level 1', 'Level 2', 'Level 3', 'Level 4', 'Level 5', '고객 지정'])
add_col(ws, 'SOP 잔여일[자동]', 13, f=lambda r: f'=IF(H{r}="","",H{r}-TODAY())', fmt='0', auto=True)
add_col(ws, '일정판정[자동]\n(30일 이내 임박)', 15, f=lambda r: f'=IF(L{r}="","",IF(I{r}="양산이관(SOP)","완료",IF(L{r}<0,"SOP 경과",IF(L{r}<=30,"임박","정상"))))', auto=True)
cf(ws, 'M5:M15', 'M5="SOP 경과"', RED); cf(ws, 'M5:M15', 'M5="임박"', YEL)
guide(ws, '사용방법: 부품별 주요 마일스톤(금형착수·T1·ISIR/PPAP 승인·SOP) 계획일과 현재단계를 기록하면 SOP까지 남은 일수와 일정 판정(30일 이내 임박, 경과)이 자동 표시됩니다. PPAP 제출레벨은 고객 요구에 따릅니다.')

# 10. 사급
ws = wb['10.사급자재_수불정산']
for r in range(5, 16):
    ws[f'J{r}'] = f'=IF(A{r}="","",IF(B{r}="무상사급",0,(F{r}+G{r})*D{r}))'
add_col(ws, '허용 로스율(%)\n(약정값)', 13, fmt='0.0%')
ws['K5'] = 0.02
add_col(ws, '초과 로스량[자동]', 13, f=lambda r: f'=IF(OR(A{r}="",K{r}=""),"",MAX(0,G{r}-E{r}*K{r}))', fmt='#,##0', auto=True)
add_col(ws, '초과로스 변상액(원)[자동]', 17, f=lambda r: f'=IF(L{r}="","",L{r}*D{r})', fmt='#,##0', auto=True, total='=SUM(M5:M15)')
ws['M16'].number_format = '#,##0'
cp(ws['K16'], ws['J16']); ws['K16'].value = None; cp(ws['L16'], ws['J16']); ws['L16'].value = None
cf(ws, 'I5:I15', 'AND(ISNUMBER(I5),ISNUMBER(K5),I5>K5)', RED)
cf(ws, 'H5:H15', 'AND(ISNUMBER(H5),H5<0)', RED)
guide(ws, '사용방법: 사급량·제품투입량·불량/로스량·단가·약정 허용 로스율을 입력하면 잔여재고, 로스율, 유상 정산금액(무상사급은 0), 허용 로스율 초과분 변상액이 자동 계산됩니다. 로스율이 허용치를 넘거나 잔여재고가 음수이면 빨간색으로 표시됩니다. 5행 허용 로스율 2%는 예시값입니다.')

# 11. ESG
ws = wb['11.ESG_원산지_점검표']
add_col(ws, '점검일', 12, fmt=DATE)
add_col(ws, '원산지증명 유효기한', 15, fmt=DATE)
add_col(ws, '개선요청 사항', 26)
cf(ws, 'I5:I15', 'I5="위험"', RED); cf(ws, 'I5:I15', 'I5="주의"', YEL)
cf(ws, 'K5:K15', 'AND(ISNUMBER(K5),K5<TODAY()+30)', YEL)
guide(ws, '사용방법: 협력사별 역내부가가치율(RVC)·중국산 소재 비중과 환경·안전·윤리 점검 점수를 입력하면 ESG 합계와 리스크 등급(양호: 80점 이상·중국산 30% 이하 / 주의: 65점 이상 / 위험)이 자동 판정됩니다. 원산지증명 유효기한이 30일 이내이면 노란색으로 표시됩니다.')

# ---- 공통: 틀 고정, 인쇄 제목행, A4 가로 폭 맞춤
def common(ws):
    ws.freeze_panes = 'B5'
    ws.print_title_rows = '1:4'
    ws.page_setup.orientation = 'landscape'; ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    ws.row_dimensions[4].height = 36
    for c in ws[4]: 
        if c.value: c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

# ---- 신규 시트 작성 도우미 (기존 시트 서식 복제)
base = wb['6.발주_납기_미납관리']
def new_sheet(title, heading, guide_text, cols, nrows=11):
    ws = wb.create_sheet(title)
    for col, (h, w, kind, fmt, f) in enumerate(cols, 1):
        cp(ws.cell(1, col), base['A1']); cp(ws.cell(2, col), base['A2'])
        cp(ws.cell(4, col), base['A4']); ws.cell(4, col).value = h
        ws.column_dimensions[L(col)].width = w
        for r in range(5, 5 + nrows):
            c = ws.cell(r, col); cp(c, base['H5'] if kind == 'auto' else base['A5'])
            c.number_format = fmt or 'General'
            if f: c.value = f(r)
    ws['A1'] = heading; ws['A2'] = guide_text
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(cols))
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(cols))
    ws.row_dimensions[1].height = base.row_dimensions[1].height; ws.row_dimensions[2].height = base.row_dimensions[2].height
    return ws

# 12. SCAR / 클레임 관리대장 (Word 양식 5 연계)
ws = new_sheet('12.SCAR_클레임_관리대장', '협력사 품질·납기 클레임(SCAR) 발행 및 8D 회신 관리대장',
    '사용방법: Word 양식 5(SCAR) 발행 시 1행씩 기록합니다. 발행일을 입력하면 봉쇄조치(24시간)·8D 회신(7일) 기한이 자동 계산되고, 기한이 지났는데 회신일이 없으면 "기한초과"로 표시됩니다. 5행은 작성 예시입니다.',
    [('통지번호', 15, 'in', None, None), ('발행일', 12, 'in', DATE, None), ('협력사명', 16, 'in', None, None), ('품번/품명', 20, 'in', None, None),
     ('발생구분', 12, 'in', None, None), ('불량·지연 수량(EA)', 13, 'in', '#,##0', None), ('손실비용(원)', 14, 'in', '#,##0', None),
     ('봉쇄 회신기한[자동]', 14, 'auto', DATE, lambda r: f'=IF(B{r}="","",B{r}+1)'), ('봉쇄 회신일', 12, 'in', DATE, None),
     ('8D 회신기한[자동]', 14, 'auto', DATE, lambda r: f'=IF(B{r}="","",B{r}+7)'), ('8D 회신일', 12, 'in', DATE, None),
     ('회신판정[자동]', 13, 'auto', None, lambda r: f'=IF(B{r}="","",IF(OR(AND(I{r}="",TODAY()>H{r}),AND(K{r}="",TODAY()>J{r}),AND(I{r}<>"",I{r}>H{r}),AND(K{r}<>"",K{r}>J{r})),"기한초과","정상"))'),
     ('비용 정산', 11, 'in', None, None), ('종결일', 12, 'in', DATE, None), ('진행상태', 11, 'in', None, None)])
ws['A5'] = 'CLM-2026-001'; ws['B5'] = datetime.datetime(2026, 12, 1); ws['C5'] = '[예시] 협력사명'; ws['D5'] = '[예시] 품번/품명'; ws['E5'] = '품질불량'; ws['F5'] = 120; ws['G5'] = 850000
ws['I5'] = datetime.datetime(2026, 12, 2); ws['M5'] = '협의중'; ws['O5'] = '8D 대기'
dv_list(ws, 'E5:E15', ['품질불량', '납기지연', '이물혼입', '포장·표기', '기타'])
dv_list(ws, 'M5:M15', ['해당없음', '협의중', '정산완료'])
dv_list(ws, 'O5:O15', ['발행', '봉쇄완료', '8D 대기', '유효성 검증', '종결'])
cf(ws, 'L5:L15', 'L5="기한초과"', RED)

# 13. 4M 변경 관리대장 (Word 양식 10 연계)
ws = new_sheet('13.4M변경_관리대장', '협력사 4M(사람·설비·자재·방법) 변경 신청·승인 관리대장',
    '사용방법: Word 양식 10(4M 변경 신청서) 접수 시 1행씩 기록합니다. 고객 통보가 필요한 변경은 고객 승인일 없이 적용예정일이 지나면 빨간색으로 표시됩니다. 초기유동관리 기간은 사내·고객 기준에 따라 입력합니다. 5행은 작성 예시입니다.',
    [('신청번호', 15, 'in', None, None), ('접수일', 12, 'in', DATE, None), ('협력사명', 16, 'in', None, None), ('품번/품명', 20, 'in', None, None),
     ('변경구분', 12, 'in', None, None), ('변경 내용', 28, 'in', None, None), ('적용 예정일', 12, 'in', DATE, None),
     ('고객 통보 필요', 11, 'in', None, None), ('고객 승인일', 12, 'in', DATE, None), ('PPAP/ISIR 제출일', 13, 'in', DATE, None),
     ('초기유동 시작일', 13, 'in', DATE, None), ('초기유동 종료일', 13, 'in', DATE, None), ('적용 LOT', 14, 'in', None, None),
     ('승인판정[자동]', 14, 'auto', None, lambda r: f'=IF(A{r}="","",IF(AND(H{r}="예",I{r}=""),IF(AND(G{r}<>"",TODAY()>=G{r}),"승인 전 적용위험","고객 승인 대기"),"적용 가능"))'),
     ('진행상태', 11, 'in', None, None)])
ws['A5'] = '4M-2026-001'; ws['B5'] = datetime.datetime(2026, 12, 3); ws['C5'] = '[예시] 협력사명'; ws['D5'] = '[예시] 품번/품명'; ws['E5'] = 'Material'
ws['F5'] = '[예시] 원소재 공급원 변경'; ws['G5'] = datetime.datetime(2027, 1, 15); ws['H5'] = '예'; ws['O5'] = '검토중'
dv_list(ws, 'E5:E15', ['Man', 'Machine', 'Material', 'Method', '생산장소', '공급원(하위협력사)', '기타'])
dv_list(ws, 'H5:H15', ['예', '아니오'])
dv_list(ws, 'O5:O15', ['접수', '검토중', '고객승인대기', '승인', '초기유동관리', '완료', '반려'])
cf(ws, 'N5:N15', 'N5="승인 전 적용위험"', RED); cf(ws, 'N5:N15', 'N5="고객 승인 대기"', YEL)

for ws in wb.worksheets: common(ws)

# 0. 표지·사용안내 (맨 앞)
ws = wb.create_sheet('0.표지_사용안내', 0)
thin = Side(style='thin', color='CBD5E1'); bd = Border(left=thin, right=thin, top=thin, bottom=thin)
hdr_font = Font(bold=True, color='FFFFFF'); hdr_fill = PatternFill('solid', fgColor='1B365D')
ws['A1'] = '자동차 구매부서 마스터 서식 모음 - 표지 및 사용안내'; ws['A1'].font = Font(bold=True, size=16, color='1B365D')
ws.merge_cells('A1:E1')
ws['A2'] = '공통 규칙: 흰색 셀 = 입력, 회색 셀 [자동] = 수식(덮어쓰지 말 것), [예시] 행은 확인 후 삭제·덮어쓰기. 각 시트는 4행 제목 고정·A4 가로 1쪽 폭으로 인쇄됩니다.'
ws.merge_cells('A2:E2'); ws['A2'].alignment = Alignment(wrap_text=True, vertical='center'); ws.row_dimensions[2].height = 34
rows = [('시트', '용도', '연계 Word 양식', '주요 자동 판정', '이번 보완 내용')]
info = [
 ('1.CR_VAVE_관리대장', '원가절감·VA/VE 과제 관리', '양식 2·6', '절감률·연간절감액, 합계 가중 절감률', '적용개시일·담당자 열, 합계행 가중 절감률, 단가 인상 경고'),
 ('2.원자재_환율_연동표', '납품대금 연동 시뮬레이션', '양식 1·9', '조정 후 단가·조정액·연동 대상 여부', '연동 임계치(약정값)·조정액·연동판정 열'),
 ('3.공급망_납기리스크', '핵심 부품 리스크 주간 점검', '양식 7·8', '재고일수·안전재고 미달', '현재고·일평균 소요·재고일수·재고판정·담당자·완료예정일 열'),
 ('4.협력사_평가표', '협력사 정기 종합평가', '-', '가중 총점·등급·재평가', '점수 0~100 입력 제한, 평가일·평가자 열, 등급 C 경고'),
 ('5.견적비교표_CBD', '견적 비교·원가분석', '양식 3', '같은 부품 내 최저가 대비 편차', '최저가 비교 오류 수정(전체 행→같은 부품끼리), 최저가 표시·선정사유 열'),
 ('6.발주_납기_미납관리', 'PO 입고·미납 관리', '양식 4', '미납잔량·입고율·지연일수', '지연일수·납기판정·담당자 열, 날짜 형식 통일'),
 ('7.금형_설비_자산대장', '대여 금형·치공구 관리', '양식 9', '잔여수명·수명경보', '점검일·차기점검일·수명경보·자산 실사일 열'),
 ('8.월간_원가절감_종합', '월간 CR 목표 대비 실적', '양식 7', '달성률·누적 달성률', '누적 목표·누적 실적·누적 달성률 열'),
 ('9.APQP_ISIR_일정관리', '신규·변경 부품 양산 이관', '양식 10', 'SOP 잔여일·일정판정', 'PPAP 제출레벨·SOP 잔여일·일정판정 열, 날짜 형식 통일'),
 ('10.사급자재_수불정산', '사급 자재 수불·정산', '-', '잔여재고·로스율·정산·초과로스 변상', '무상사급 정산 0 처리, 허용 로스율·초과 로스량·변상액 열'),
 ('11.ESG_원산지_점검표', '원산지·ESG 자가진단', '양식 9', 'ESG 합계·리스크 등급', '점검일·원산지증명 유효기한·개선요청 열, 등급 색 표시'),
 ('12.SCAR_클레임_관리대장', '클레임 발행·8D 회신 관리 (신규)', '양식 5', '회신기한·기한초과', '신규 시트'),
 ('13.4M변경_관리대장', '협력사 4M 변경 관리 (신규)', '양식 10', '고객 승인 전 적용 위험', '신규 시트'),
]
for i, row in enumerate(rows + info):
    for j, v in enumerate(row):
        c = ws.cell(4 + i, 1 + j, v); c.border = bd; c.alignment = Alignment(wrap_text=True, vertical='center')
        if i == 0: c.font = hdr_font; c.fill = hdr_fill; c.alignment = Alignment(horizontal='center', vertical='center')
r0 = 4 + len(info) + 2
ws.cell(r0, 1, '문서 관리 (번호·승인은 사내 기준에 따라 담당자가 기재)').font = Font(bold=True, color='1B365D')
for j, h in enumerate(['구분', '문서번호', 'Rev', '작성', '검토', '승인']):
    pass
labels = [('문서번호', ''), ('Rev', ''), ('관리부서', '')]
for k, (a, b) in enumerate(labels):
    ws.cell(r0 + 1 + k, 1, a).border = bd; ws.cell(r0 + 1 + k, 1).fill = PatternFill('solid', fgColor='F1F5F9'); ws.cell(r0 + 1 + k, 2, b).border = bd
for j, h in enumerate(['작성', '검토', '승인']):
    c = ws.cell(r0 + 1, 3 + j, h); c.font = hdr_font; c.fill = hdr_fill; c.alignment = Alignment(horizontal='center'); c.border = bd
    ws.cell(r0 + 2, 3 + j).border = bd; ws.cell(r0 + 3, 3 + j).border = bd
ws.row_dimensions[r0 + 2].height = 40
r1 = r0 + 6
ws.cell(r1, 1, '개정 이력').font = Font(bold=True, color='1B365D')
for j, h in enumerate(['일자', '구분', '내용', '작성', '승인']):
    c = ws.cell(r1 + 1, 1 + j, h); c.font = hdr_font; c.fill = hdr_fill; c.border = bd; c.alignment = Alignment(horizontal='center')
hist = ('2026-12-15', '보완(초안)', '시트 1~11 판정·관리 열 추가, 견적비교 최저가 수식 오류 수정, 사급 무상 정산 수정, 표지·12·13 시트 신설 (미승인)', '', '')
for j, v in enumerate(hist):
    c = ws.cell(r1 + 2, 1 + j, v); c.border = bd; c.alignment = Alignment(wrap_text=True, vertical='center')
for k in range(3):
    for j in range(5): ws.cell(r1 + 3 + k, 1 + j).border = bd
for col, w in zip('ABCDE', (24, 28, 16, 34, 52)): ws.column_dimensions[col].width = w
ws.page_setup.orientation = 'landscape'; ws.page_setup.paperSize = ws.PAPERSIZE_A4
ws.sheet_properties.pageSetUpPr.fitToPage = True; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
wb.active = 0
wb.save(out)
print('saved', out)
