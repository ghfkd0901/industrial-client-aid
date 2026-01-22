import streamlit as st
import pandas as pd

# 페이지 설정 (레이아웃을 넓게 씀)
st.set_page_config(page_title="PSM 규정량 분석 시스템", layout="wide")

# --- 설정: 구글 시트 주소 ---
SHEET_URL = "https://docs.google.com/spreadsheets/d/1ZwuT0NihpFzE-AxnKocIKN-DbZd-Q5fqbIvvhx6AJJg/edit?usp=sharing"

# --- 1. 제목 ---
st.title("⚖️ 연료별 PSM 취급 규정량 분석 (계량기 현황 포함)")

# --- 2. [복구] 로직 명세 섹션 (요청하신 스타일 적용) ---
with st.expander("🛠️ 데이터 처리 로직 및 원본 데이터 (Click to open)", expanded=False):
    # f-string을 사용하여 SHEET_URL 변수를 링크에 바로 적용
    st.markdown(f"""
    ### 1. 데이터 수집 (Data Ingestion)
    * **원본 데이터:** [📄 구글 스프레드시트 바로가기]({SHEET_URL}) 👈 클릭 시 이동
    * **소스 연동:** 위 시트의 데이터를 실시간 CSV로 변환하여 로드
    * **데이터 정제:** 컬럼명 공백 제거 및 표준화 수행

    ### 2. 핵심 필터링 (Filtering)
    분석 정확도를 위해 아래 조건에 부합하는 데이터만 추출합니다.
    * **용도 제한:** `사용량구분`이 **'산업용'**인 데이터
    * **상태 제한:** `사용중구분`이 **'사용중'**인 시설
    * **결측 보정:** 연소기 열량 데이터 오류 시 `0`으로 처리

    ### 3. 데이터 집계 (Aggregation)
    * **그룹화 기준:** `고객명` 및 `주소(KEY)` 단위로 통합
    * **열량 산출:** 동일 사업장의 모든 연소기 열량 합산 (`Sum`)
    * **계량기 산출:** 중복을 제외한 고유 계량기 번호 개수 산출 (`Count Unique`)

    ### 4. PSM R값 산출 공식 (Calculation)
    """)
    
    st.latex(r'''
    \begin{aligned}
    & \text{1. 일일 총 열량(kcal)} = \text{명판 열량 합계(kcal/h)} \times 24 \\
    & \text{2. LNG 환산(kg)} = \frac{\text{일일 총 열량}}{9,190} \times 0.78 \\
    & \text{3. LPG 환산(kg)} = \frac{\text{일일 총 열량}}{11,040} \\
    & \text{4. R값(규정량 비율)} = \frac{\text{LNG 환산량}}{50,000} \quad \text{또는} \quad \frac{\text{LPG 환산량}}{5,000}
    \end{aligned}
    ''')
    
    st.markdown("""
    ---
    * **시각화 기준:** 산출된 R값이 **1.0 이상**일 경우 붉은색으로 강조 표시 (중점 관리 대상)
    * **참고:** 사이드바의 슬라이더를 통해 열량 합계 필터링이 가능합니다.
    """)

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
        
        # [NEW] 설치일자 전처리 (YYYYMMDD 문자열 -> Datetime 객체)
        # 오류 발생(날짜 형식이 아님) 시 NaT로 처리됨
        if '설치일자' in df.columns:
            df['설치일자'] = pd.to_datetime(df['설치일자'].astype(str), format='%Y%m%d', errors='coerce')

        summary = df.groupby(['고객명', 'KEY']).agg({
            '연소기열량': 'sum',
            '계량기번호': 'nunique'
        }).reset_index()

        summary.rename(columns={'계량기번호': '계량기_개수', '연소기열량': '연소기 열량'}, inplace=True)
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
    with st.spinner('구글 스프레드시트에서 데이터를 불러오는 중입니다...'):
        summary_raw, df_raw = load_and_process_data(SHEET_URL)
    
    if summary_raw.empty:
        st.warning("데이터를 불러올 수 없거나, 조건에 맞는 데이터가 없습니다.")
    else:
        # --------------------------------------------------------------------------------
        # 🔍 사이드바 필터 설정
        # --------------------------------------------------------------------------------
        st.sidebar.header("🔍 분석 필터 설정")
        
        psm_filter_option = st.sidebar.selectbox(
            "대상 구분 (R값 1.0 기준)",
            ["전체 보기", "LPG PSM 대상 (R >= 1)", "LNG PSM 대상 (R >= 1)"]
        )

        st.sidebar.markdown("---")
        
        # 슬라이더: 최대값은 데이터 내 최대 열량으로 자동 설정
        max_heat_val = int(summary_raw['연소기 열량'].max())
        
        min_heat_cap = st.sidebar.slider(
            "최소 연소기 열량 합계 (kcal/h)", 
            min_value=0, 
            max_value=max_heat_val,
            value=0, 
            step=10000,
            help="슬라이더를 움직여 설정된 열량 이상인 업체만 필터링합니다."
        )

        # --- 필터링 로직 적용 ---
        summary = summary_raw.copy()

        # 1. 열량 필터
        if min_heat_cap > 0:
            summary = summary[summary['연소기 열량'] >= min_heat_cap]

        # 2. PSM 구분 필터
        if psm_filter_option == "LPG PSM 대상 (R >= 1)":
            summary = summary[summary['LPG_R값'] >= 1.0]
        elif psm_filter_option == "LNG PSM 대상 (R >= 1)":
            summary = summary[summary['LNG_R값'] >= 1.0]

        # 3. 상세 데이터 동기화
        target_keys = summary['KEY'].tolist()
        details_base = df_raw[df_raw['KEY'].isin(target_keys)]

        # --------------------------------------------------------------------------------
        # 📊 상단 지표 (Cards)
        # --------------------------------------------------------------------------------
        c1, c2, c3, c4, c5 = st.columns(5) 
        
        with c1: st.metric("현재 리스트 업체 수", f"{len(summary):,} 건")
        with c2: st.metric("총 계량기 수", f"{summary['계량기_개수'].sum():,} 개")
        with c3: st.metric("총 연소기 수", f"{len(details_base):,} 개")
        with c4: st.metric("LNG PSM 대상", f"{len(summary[summary['LNG_R값'] >= 1.0])} 건")
        with c5: st.metric("LPG PSM 대상", f"{len(summary[summary['LPG_R값'] >= 1.0])} 건")

        st.divider()

        # --------------------------------------------------------------------------------
        # 🖼️ 좌우 분할 레이아웃
        # --------------------------------------------------------------------------------
        col_left, col_right = st.columns([1, 1], gap="medium")

        # === [왼쪽] 분석 결과 요약 ===
        with col_left:
            st.subheader(f"📊 {psm_filter_option} 요약")
            
            # [오와 열 맞추기] 오른쪽 검색창 높이만큼 빈 공간 삽입
            st.markdown(
                """
                <div style="height: 68px; display: flex; align-items: center; color: gray; font-size: 0.8rem;">
                    전체적인 위험군 및 R값 현황을 확인하세요.<br>
                    (사이드바 필터 적용됨)
                </div>
                """, 
                unsafe_allow_html=True
            )
            
            summary_format = {
                '계량기_개수': '{:,.0f} 개',
                '연소기 열량': '{:,.0f}',
                'LNG_R값': '{:,.4f}', 'LPG_R값': '{:,.4f}'
            }
            def style_psm(val):
                return 'background-color: #FFEBEE; color: #D32F2F; font-weight: bold;' if val >= 1.0 else ''

            display_cols = ['고객명', 'KEY', '계량기_개수', '연소기 열량', 'LNG_R값', 'LPG_R값']
            
            st.dataframe(
                summary[display_cols].sort_values('LPG_R값', ascending=False)
                .style.format(summary_format)
                .map(style_psm, subset=['LNG_R값', 'LPG_R값']),
                use_container_width=True,
                height=600, 
                hide_index=True
            )

        # === [오른쪽] 상세 검색 및 내역 ===
        with col_right:
            st.subheader("🕵️‍♀️ 업체별 상세 내역")
            
            # 검색창
            unique_customers = sorted(details_base['고객명'].unique())
            selected_customers = st.multiselect(
                "업체명 검색 (왼쪽 리스트 참고)", 
                options=unique_customers,
                placeholder="업체명을 선택하면 상세 내역이 표시됩니다."
            )

            if selected_customers:
                details_view = details_base[details_base['고객명'].isin(selected_customers)]
            else:
                details_view = details_base

            # 컬럼 선택
            preferred_cols = ['고객명', 'KEY', '계량기번호', '모델명', '연소기명', '연소기열량', '제조번호', '설치일자']
            valid_cols = [col for col in preferred_cols if col in details_view.columns]
            if not valid_cols: valid_cols = details_view.columns.tolist()

            # [NEW] 상세 내역 포맷팅 설정
            detail_format = {
                '연소기열량': '{:,.0f}',       # 콤마 표기
                '설치일자': '{:%Y-%m-%d}'    # 날짜 포맷 (YYYY-MM-DD)
            }

            st.caption(f"검색 결과: {len(details_view)} 건의 연소기")
            
            st.dataframe(
                details_view[valid_cols].sort_values(['고객명', 'KEY'])
                .style.format(detail_format), # 포맷 적용
                use_container_width=True,
                height=600,
                hide_index=True
            )

except Exception as e:
    st.error(f"화면 구성 중 오류 발생: {e}")