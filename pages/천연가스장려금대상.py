import streamlit as st
import pandas as pd

# 페이지 기본 설정
st.set_page_config(
    page_title="산업용 장려금 대상 분석",
    page_icon="🏭",
    layout="wide"
)

# --- 비즈니스 로직 함수: 장려금 대상 기간 계산 ---
def get_target_period(install_date):
    """
    설치일자를 입력받아 장려금 산정 대상 기간(판매량 확인 필요 월)을 반환
    """
    if pd.isna(install_date):
        return "-"  # 날짜가 없으면 하이픈 처리
    
    year = install_date.year
    month = install_date.month
    
    # 1. 1월 ~ 5월 설치 : 설치연도 6~8월
    if 1 <= month <= 5:
        return f"{year}년 6월 ~ 8월"
    
    # 2. 6월 설치 : 설치연도 7~8월 및 차년도 6월
    elif month == 6:
        return f"{year}년 7,8월 / {year+1}년 6월"
    
    # 3. 7월 설치 : 설치연도 8월 및 차년도 6~7월
    elif month == 7:
        return f"{year}년 8월 / {year+1}년 6,7월"
    
    # 4. 8월 ~ 12월 설치 : 설치 차년도 6~8월
    elif 8 <= month <= 12:
        return f"{year+1}년 6월 ~ 8월"
    
    return "-"

# 데이터 로드 함수 (구글 스프레드시트 연동으로 수정됨)
# ttl=600: 데이터 변경 사항 반영을 위해 캐시를 600초(10분)마다 갱신
@st.cache_data(ttl=600)
def load_data(sheet_url):
    try:
        # 구글 시트 URL을 CSV 내보내기 URL로 변환
        # 원본: https://docs.google.com/spreadsheets/d/{ID}/edit...
        # 변환: https://docs.google.com/spreadsheets/d/{ID}/export?format=csv
        if "docs.google.com/spreadsheets" in sheet_url:
            try:
                sheet_id = sheet_url.split("/d/")[1].split("/")[0]
                csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv"
            except IndexError:
                # URL 형식이 예기치 않은 경우 원본 시도
                csv_url = sheet_url
        else:
            csv_url = sheet_url

        # CSV로 읽기
        df = pd.read_csv(csv_url)
            
        # 1. '사용량 구분'이 '산업용'인 데이터만 필터링
        if '사용량 구분' in df.columns:
            df = df[df['사용량 구분'] == '산업용']
        
        # 2. [핵심 수정] 날짜 전처리 로직 강화
        # 숫자가 아닌 값(NaN 등)을 0으로 채우고, 문자열로 변환 후 소수점(.0) 제거
        df['설치일자_str'] = df['설치일자'].fillna(0).astype(str).str.split('.').str[0]
        
        # 날짜 변환 (에러 발생 시 NaT로 처리)
        df['설치일자_datetime'] = pd.to_datetime(df['설치일자_str'], format='%Y%m%d', errors='coerce')
        
        # 3. 날짜가 제대로 변환되지 않은 행(NaT)은 분석에서 제외 (1970년 방지)
        df = df.dropna(subset=['설치일자_datetime'])
        
        # 4. 연도와 월 컬럼 추출
        df['설치연도'] = df['설치일자_datetime'].dt.year
        df['설치월'] = df['설치일자_datetime'].dt.month

        # 5. 판매량 준비 가이드 컬럼 생성
        df['판매량 준비 기간'] = df['설치일자_datetime'].apply(get_target_period)
        
        return df
    except Exception as e:
        st.error(f"데이터 로드 중 오류 발생: {e}\n\n구글 시트의 공유 권한이 '링크가 있는 모든 사용자 보기'로 되어있는지 확인해주세요.")
        return pd.DataFrame()

def main():
    st.title("🏭 산업용 신설 연소기 및 장려금 대상 조회")
    
    # --- 상단 규정 안내 ---
    with st.expander("📋 지급제한 및 설치시기별 장려금 대상물량 기준 확인", expanded=True):
        st.markdown("""
        ### **1. 지급제한**
        * **신·증설 설비에 대하여 1회한도 지급**
        * 천연가스 공급규정 제33조(산업용요금) 제1항에 의한 **‘제조공정용’** 천연가스 사용설비의 신설 또는 증설에 대하여 지급하며, **부대시설 신설 또는 증설은 지급대상에서 제외**
        * 동일 장소에 하나의 천연가스 사용시설을 설치한 경우 두 종류 이상의 장려금을 신청할 수 없으며 천연가스 공급규정에 의한 **주 용도에 해당하는 장려금을 지급**
        * **시험용·연구용 설비**는 지급대상에서 제외
        * 기존에 여타장소에 설치 및 사용되었던 설비인 경우 지급대상에서 제외
        * 신청자가 판매를 목적으로 하는 에너지(열·전기)공급사업자인 경우 지급대상에서 제외
        * 타 연료(액화석유가스 등)에서 천연가스로 연료를 전환한 경우 산업용 장려금 지급대상이 되는 신설 또는 증설에 해당하지 아니한 경우 지급대상에서 제외

        ### **2. 설치시기 및 장려금 대상물량**
        | 설치시기 | 장려금 대상물량 (신설/증설 공통) |
        | :--- | :--- |
        | **1월 ~ 5월 설치** | **설치연도 6~8월** 사용량 (증설: 전년대비 추가량) |
        | **6월 설치** | **설치연도 7~8월** 및 **차년도 6월** 사용량 (증설: 전년대비 추가량) |
        | **7월 설치** | **설치연도 8월** 및 **차년도 6~7월** 사용량 (증설: 전년대비 추가량) |
        | **8월 ~ 12월 설치** | **차년도 6~8월** 사용량 (증설: 전년대비 추가량) |
        """)

    st.divider()

    # --- 구글 스프레드시트 설정 ---
    SHEET_URL = "https://docs.google.com/spreadsheets/d/1ZwuT0NihpFzE-AxnKocIKN-DbZd-Q5fqbIvvhx6AJJg/edit?usp=sharing"
    
    st.info(f"🌐 구글 스프레드시트 데이터를 분석합니다: [바로가기]({SHEET_URL})")
    
    # 데이터 로드
    df = load_data(SHEET_URL)

    if df.empty:
        st.warning("'산업용' 데이터가 없거나, 설치일자 형식이 올바르지 않은 데이터만 존재합니다. (혹은 시트 권한을 확인해주세요)")
        st.stop()

    # --- 사이드바 설정 ---
    with st.sidebar:
        st.header("🔍 조회 옵션")
        
        # 조회 모드 선택
        view_mode = st.radio("조회 방식 선택", ["월간 조회", "연간 조회"])
        
        st.divider()
        
        # 연도 선택
        available_years = sorted(df['설치연도'].dropna().astype(int).unique(), reverse=True)
        if not available_years:
             st.error("유효한 설치 연도 데이터가 없습니다.")
             st.stop()

        selected_year = st.selectbox("설치 연도", available_years)
        
        # 월 선택 (월간 조회 시)
        selected_month = None
        if view_mode == "월간 조회":
            selected_month = st.selectbox("설치 월", range(1, 13))
            
    # --- 데이터 필터링 ---
    if view_mode == "월간 조회":
        filtered_df = df[
            (df['설치연도'] == selected_year) & 
            (df['설치월'] == selected_month)
        ].copy()
        period_title = f"{selected_year}년 {selected_month}월"
    else: # 연간 조회
        filtered_df = df[
            (df['설치연도'] == selected_year)
        ].copy()
        period_title = f"{selected_year}년 전체"

    # --- 메인 결과 화면 ---
    st.subheader(f"📊 {period_title} 신설 내역 (산업용)")
    
    col1, col2 = st.columns(2)
    with col1:
        st.metric("총 대상 건수", f"{len(filtered_df)} 건")
    with col2:
        if not filtered_df.empty:
            unique_companies = filtered_df['고객명'].nunique()
            st.metric("설치 업체 수", f"{unique_companies} 개사")
        else:
             st.metric("설치 업체 수", "-")

    st.divider()

    # --- 상세 데이터 테이블 ---
    if not filtered_df.empty:
        st.write("📋 **장려금 신청 대상 상세 리스트** (우측 끝 '판매량 준비 기간' 확인)")
        
        # 보여줄 컬럼
        display_cols = [
            '설치일자_datetime', 
            '고객명', '판매량 준비 기간', 
            '연소기명', '연소기 구분', '연소기 열량', 
            '도로명주소', '업종명'
        ]
        
        # 실제 있는 컬럼만
        valid_cols = [c for c in display_cols if c in filtered_df.columns]
        
        # 데이터프레임 표시
        st.dataframe(
            filtered_df[valid_cols].sort_values(by='설치일자_datetime', ascending=False),
            use_container_width=True,
            hide_index=True,
            column_config={
                "판매량 준비 기간": st.column_config.TextColumn(
                    "📊 판매량 준비 기간 (Target)",
                    help="장려금 산정을 위해 판매량(사용량) 데이터를 뽑아야 하는 기간입니다.",
                    width="medium"
                ),
                "설치일자_datetime": st.column_config.DateColumn(
                    "설치일자",
                    format="YYYY-MM-DD"
                )
            }
        )
        
        # 다운로드 시에는 datetime 객체를 string으로 변환해서 저장
        download_df = filtered_df[valid_cols].copy()
        download_df['설치일자_datetime'] = download_df['설치일자_datetime'].dt.strftime('%Y-%m-%d')
        download_df = download_df.rename(columns={'설치일자_datetime': '설치일자'})
        
        csv = download_df.to_csv(index=False).encode('utf-8-sig')
        st.download_button(
            label="📥 조회 결과 다운로드 (CSV)",
            data=csv,
            file_name=f"산업용_장려금대상_{period_title}.csv",
            mime='text/csv',
        )
        
    else:
        st.info(f"{period_title}에 해당하는 신설 데이터가 없습니다.")

if __name__ == "__main__":
    main()