import os
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="YES24 IT 수험서 판매지수 트래커", page_icon="📚", layout="wide")

CSV_PATH = os.path.join("data", "sales_history.csv")

st.title("📚 YES24 IT 수험서 판매지수 트래커")
st.caption("매일 오전 9시(KST) 자동으로 업데이트되는 IT 수험서 판매지수 대시보드입니다.")

if not os.path.exists(CSV_PATH):
    st.warning(
        "아직 수집된 데이터 파일(`data/sales_history.csv`)이 없습니다. "
        "GitHub 저장소의 **Actions** 탭에서 `Daily YES24 SQLD Crawl`을 먼저 수동 실행해 주세요!"
    )
    st.stop()

df = pd.read_csv(CSV_PATH, dtype={"book_id": str})
df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")

# 이전 데이터(keyword 컬럼 없는 경우) 호환 처리
if "keyword" not in df.columns:
    df["keyword"] = "전체"

keywords = sorted(df["keyword"].dropna().unique().tolist())
selected_keyword = st.selectbox("🔎 모니터링할 자격증(키워드) 선택:", options=["전체"] + keywords)

if selected_keyword != "전체":
    df = df[df["keyword"] == selected_keyword].copy()

dates = sorted(df["date"].unique())
latest_date = dates[-1]
prev_date = dates[-2] if len(dates) >= 2 else None

latest_df = df[df["date"] == latest_date].copy()

# 전일 대비 증감 계산
if prev_date:
    prev_df = df[df["date"] == prev_date][["book_id", "sales_index"]].rename(
        columns={"sales_index": "prev_sales_index"}
    )
    latest_df = latest_df.merge(prev_df, on="book_id", how="left")
    latest_df["diff"] = latest_df["sales_index"] - latest_df["prev_sales_index"].fillna(latest_df["sales_index"])
else:
    latest_df["diff"] = 0

latest_df = latest_df.sort_values(by="sales_index", ascending=False).reset_index(drop=True)
latest_df["순위"] = latest_df.index + 1

# 상단 요약 카드
col1, col2, col3 = st.columns(3)
col1.metric("최근 업데이트", latest_date)
col2.metric("추적 중인 도서 수", f"{len(latest_df)}권")

if not latest_df.empty:
    top_book = latest_df.iloc[0]
    col3.metric(
        "판매지수 1위 도서",
        f"{int(top_book['sales_index']):,}",
        f"{int(top_book['diff']):+,} (전일 대비)" if prev_date else "첫 수집 데이터",
    )

st.divider()

# 도서 순위 테이블
st.subheader(f"🏆 판매지수 순위 ({latest_date} 기준)")
display_df = latest_df[["순위", "keyword", "title", "publisher", "price", "sales_index", "diff", "link"]].rename(
    columns={
        "keyword": "키워드",
        "title": "도서명",
        "publisher": "출판사",
        "price": "판매가",
        "sales_index": "판매지수",
        "diff": "전일 대비",
        "link": "YES24 링크",
    }
)

st.dataframe(
    display_df,
    use_container_width=True,
    hide_index=True,
    column_config={
        "판매지수": st.column_config.NumberColumn(format="%d"),
        "전일 대비": st.column_config.NumberColumn(format="%+d"),
        "YES24 링크": st.column_config.LinkColumn("YES24 링크", display_text="바로가기"),
    },
)

# 일자별 판매지수 변동 추이 차트
st.subheader("📈 도서별 판매지수 변동 추이")
top5_titles = latest_df["title"].head(5).tolist()
selected_titles = st.multiselect(
    "그래프로 비교할 도서를 선택하세요:",
    options=latest_df["title"].tolist(),
    default=top5_titles,
)

if selected_titles:
    chart_df = df[df["title"].isin(selected_titles)].sort_values("date")
    fig = px.line(
        chart_df,
        x="date",
        y="sales_index",
        color="title",
        markers=True,
        labels={"date": "날짜", "sales_index": "판매지수", "title": "도서명"},
    )
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("위에서 비교할 도서를 1권 이상 선택해 주세요.")
