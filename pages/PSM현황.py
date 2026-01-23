import streamlit as st
import pandas as pd

# 1. 페이지 설정
st.set_page_config(page_title="PSM 규정량 분석 시스템", layout="wide")

# --- 설정: 구글 시트 주소 ---
SHEET_URL = "https://docs.google.com/spreadsheets/d/1ZwuT0NihpFzE-AxnKocIKN-DbZd-Q5fqbIvvhx6AJJg/edit?usp=sharing"

# --- 1. 제목 ---
st.title("⚖️ 연료별 PSM 취급 규정량 분석 (계량기 현황 포함)")

# --- 2. 로직 명세 섹션 ---
with st.expander("🛠️ 데이터 처리 로직 및 원본 데이터 (Click to open)", expanded=False):
    st.markdown(f"""
    ### 1. 데이터 수집 (Data Ingestion)
    * **원본 데이터:** [📄 구글 스프레드시트 바로가기]({SHEET_URL}) 👈 클릭 시 이동
    * **소스 연동:** 위 시트의 데이터를 실시간 CSV로 변환하여 로드
    * **데이터 정제:** 컬럼명 공백 제거 및 표준화 수행

    ### 2. 핵심 필터링 (Filtering)
    분석 정확도를 위해 아래 조건에 부합하는 데이터만 추출합니다.
    * **용도 제한:** `사용량구분`이 **'산업용'**인 데이터
    * **상태 제한:** `사용중구분`이 **'사용중'**인 시설 (철거 시설 제외)
    * **결측 보정:** 연소기 열량 데이터 오류 시 `0`으로 처리

    ### 3. 데이터 집계 (Aggregation)
    * **그룹화 기준:** `고객명` 및 `주소(KEY)` 단위로 통합
    * **열량 산출:** 동일 사업장의 모든 연소기 열량 합산 (`Sum`)
    * **계량기 산출:** 중복을 제외한 고유 계량기 번호 개수 산출 (`Count Unique`)
    * **연소기 산출:** 해당 사업장에 등록된 전체 연소기 대수 산출 (`Count`)
    """)
    
    st.latex(r'''
    \begin{aligned}
    & \text{1. 일일 총 열량(kcal)} = \text{명판 열량 합계(kcal/h)} \times 24 \\
    & \text{2. LNG 환산(kg)} = \frac{\text{일일 총 열량}}{9,190} \times 0.78 \\
    & \text{3. LPG 환산(kg)} = \frac{\text{일일 총 열량}}{11,040} \\
    & \text{4. R값(규정량 비율)} = \frac{\text{LNG 환산량}}{50,000} \quad \text{또는} \quad \frac{\text{LPG 환산량}}{5,000}
    \end{aligned}
    ''')

# --- 데이터 로드 및 전처리 함수 ---
@st.cache_data(ttl=600)
def load_and_process_data(sheet_url):
    try:
        if "docs.google.com/spreadsheets" in sheet_url:
            try:
                sheet_id = sheet_url.split("/d/")[1].split("/")[0]
                csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv"
            except IndexError:
                csv_url = sheet_url
        else:
            csv_url = sheet_url

        df = pd.read_csv(csv_url)
        df.columns = df.columns.str.replace(' ', '')

        # 필수 필터링: 산업용이면서 현재 사용 중인 데이터만
        if '사용량구분' in df.columns:
            df = df[df['사용량구분'] == '산업용']
        if '사용중구분' in df.columns:
            df = df[df['사용중구분'] == '사용중']

        if df.empty:
            return pd.DataFrame(), pd.DataFrame()

        df['고객번호'] = df['고객번호'].astype(str)
        df['번지'] = df['번지'].astype(str)
        df['KEY'] = df['고객번호'] + "_" + df['번지']
        df['연소기열량'] = pd.to_numeric(df['연소기열량'], errors='coerce').fillna(0)
        
        # 설치일자만 날짜로 변환
        if '설치일자' in df.columns:
            df['설치일자'] = pd.to_datetime(df['설치일자'].astype(str).str.strip(), format='%Y%m%d', errors='coerce')

        # 업체별 요약 집계 (연소기 개수 포함)
        summary = df.groupby(['고객명', 'KEY']).agg({
            '연소기열량': 'sum',
            '계량기번호': 'nunique',
            '고객번호': 'count'
        }).reset_index()

        summary.rename(columns={
            '계량기번호': '계량기_개수', 
            '연소기열량': '연소기 열량',
            '고객번호': '연소기_개수'
        }, inplace=True)

        summary['일일_총_열량'] = summary['연소기 열량'] * 24
        summary['LNG_환산_kg'] = (summary['일일_총_열량'] / 9190) * 0.78
        summary['LPG_환산_kg'] = summary['일일_총_열량'] / 11040
        summary['LNG_R값'] = summary['LNG_환산_kg'] / 50000
        summary['LPG_R값'] = summary['LPG_환산_kg'] / 5000

        return summary, df

    except Exception as e:
        st.error(f"데이터 처리 중 오류 발생: {e}")
        return pd.DataFrame(), pd.DataFrame()

# --- 메인 실행 로직 ---
try:
    with st.spinner('데이터를 불러오는 중입니다...'):
        summary_raw, df_raw = load_and_process_data(SHEET_URL)
    
    if summary_raw.empty:
        st.warning("분석 가능한 데이터가 없습니다.")
    else:
        # 사이드바 필터
        st.sidebar.header("🔍 분석 필터 설정")
        psm_filter_option = st.sidebar.selectbox("대상 구분 (R값 1.0 기준)", ["전체 보기", "LPG PSM 대상 (R >= 1)", "LNG PSM 대상 (R >= 1)"])
        
        max_heat_val = int(summary_raw['연소기 열량'].max())
        min_heat_cap = st.sidebar.slider("최소 연소기 열량 합계 (kcal/h)", 0, max_heat_val, 0, step=10000)

        summary_base = summary_raw.copy()
        if min_heat_cap > 0:
            summary_base = summary_base[summary_base['연소기 열량'] >= min_heat_cap]
        if psm_filter_option == "LPG PSM 대상 (R >= 1)":
            summary_base = summary_base[summary_base['LPG_R값'] >= 1.0]
        elif psm_filter_option == "LNG PSM 대상 (R >= 1)":
            summary_base = summary_base[summary_base['LNG_R값'] >= 1.0]

        target_keys = summary_base['KEY'].tolist()
        details_base = df_raw[df_raw['KEY'].isin(target_keys)]

        # 상단 지표
        c1, c2, c3, c4, c5 = st.columns(5) 
        with c1: st.metric("업체 수", f"{len(summary_base):,} 건")
        with c2: st.metric("총 계량기 수", f"{summary_base['계량기_개수'].sum():,} 개")
        with c3: st.metric("총 연소기 수", f"{len(details_base):,} 개")
        with c4: st.metric("LNG PSM 대상", f"{len(summary_base[summary_base['LNG_R값'] >= 1.0])} 건")
        with c5: st.metric("LPG PSM 대상", f"{len(summary_base[summary_base['LPG_R값'] >= 1.0])} 건")
        st.divider()

        col_left, col_right = st.columns([1, 1], gap="medium")

        # === [왼쪽] 분석 결과 요약 (연소기 개수 포함) ===
        with col_left:
            st.subheader(f"📊 {psm_filter_option} 요약")
            left_unique_customers = sorted(summary_base['고객명'].unique())
            selected_left_customers = st.multiselect("업체명 검색 (요약)", options=left_unique_customers, key="left_search")
            
            summary_display = summary_base[summary_base['고객명'].isin(selected_left_customers)] if selected_left_customers else summary_base
            
            summary_format = {'계량기_개수': '{:,.0f} 개', '연소기_개수': '{:,.0f} 대', '연소기 열량': '{:,.0f}', 'LNG_R값': '{:,.4f}', 'LPG_R값': '{:,.4f}'}
            def style_psm(val):
                return 'background-color: #FFEBEE; color: #D32F2F; font-weight: bold;' if isinstance(val, (int, float)) and val >= 1.0 else ''

            st.dataframe(
                summary_display[['고객명', 'KEY', '계량기_개수', '연소기_개수', '연소기 열량', 'LNG_R값', 'LPG_R값']].sort_values('LPG_R값', ascending=False)
                .style.format(summary_format).map(style_psm, subset=['LNG_R값', 'LPG_R값']),
                use_container_width=True, height=600, hide_index=True
            )

        # === [오른쪽] 상세 내역 (철거일자 제외) ===
        with col_right:
            st.subheader("🕵️‍♀️ 업체별 상세 내역")
            right_unique_customers = sorted(details_base['고객명'].unique())
            selected_right_customers = st.multiselect("업체명 검색 (상세)", options=right_unique_customers, key="right_search")
            details_view = details_base[details_base['고객명'].isin(selected_right_customers)] if selected_right_customers else details_base

            def safe_date_format(val):
                return val.strftime('%Y-%m-%d') if pd.notna(val) else "-"

            # 표시할 컬럼에서 '철거일자' 제외
            preferred_cols = ['고객명', 'KEY', '계량기번호', '모델명', '연소기명', '연소기열량', '제조번호', '설치일자']
            valid_cols = [col for col in preferred_cols if col in details_view.columns]

            st.caption(f"검색 결과: {len(details_view):,} 건")
            st.dataframe(
                details_view[valid_cols].sort_values(['고객명', 'KEY'])
                .style.format({
                    '연소기열량': '{:,.0f}',
                    '설치일자': safe_date_format
                }),
                use_container_width=True, height=600, hide_index=True
            )

except Exception as e:
    st.error(f"화면 구성 중 오류 발생: {e}")