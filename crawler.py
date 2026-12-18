import os
import re
import time
from datetime import datetime, timedelta, timezone
import pandas as pd
import requests
from bs4 import BeautifulSoup

# 한국 시간(KST) 기준 오늘 날짜
KST = timezone(timedelta(hours=9))
TODAY = datetime.now(KST).strftime("%Y-%m-%d")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}

DATA_DIR = "data"
CSV_PATH = os.path.join(DATA_DIR, "sales_history.csv")


def get_sales_index(book_url):
    """도서 상세 페이지에서 판매지수(숫자)만 추출합니다."""
    try:
        res = requests.get(book_url, headers=HEADERS, timeout=10)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")

        # 판매지수 영역 찾기 (span.gd_sellNum)
        sell_tag = soup.select_one("span.gd_sellNum")
        if sell_tag:
            text = sell_tag.get_text(strip=True)
            match = re.search(r"판매지수\s*([\d,]+)", text)
            if match:
                return int(match.group(1).replace(",", ""))
    except Exception as e:
        print(f"판매지수 추출 실패 ({book_url}): {e}")
    return 0


def crawl_yes24_sqld(max_books=20):
    """YES24에서 SQLD 검색 결과 상위 도서 정보를 수집합니다."""
    search_url = "https://www.yes24.com/Product/Search?domain=ALL&query=SQLD&page=1"
    res = requests.get(search_url, headers=HEADERS, timeout=10)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    items = soup.select("#yesSchList > li")
    records = []

    for item in items[:max_books]:
        title_tag = item.select_one("a.gd_name")
        if not title_tag:
            continue

        title = title_tag.get_text(strip=True)
        href = title_tag.get("href", "")
        link = "https://www.yes24.com" + href if href.startswith("/") else href

        # 상품번호(book_id) 추출
        id_match = re.search(r"/Goods/(\d+)", link)
        book_id = id_match.group(1) if id_match else title

        # 저자 / 출판사 / 출간일 / 가격
        auth_tag = item.select_one("span.authPub.info_auth")
        author = auth_tag.get_text(strip=True) if auth_tag else "-"

        pub_tag = item.select_one("span.authPub.info_pub")
        publisher = pub_tag.get_text(strip=True) if pub_tag else "-"

        date_tag = item.select_one("span.authPub.info_date")
        pub_date = date_tag.get_text(strip=True) if date_tag else "-"

        price_tag = item.select_one("strong.txt_num > em.yes_b")
        price = price_tag.get_text(strip=True) if price_tag else "-"

        # 상세 페이지에서 판매지수 수집
        sales_index = get_sales_index(link)
        print(f"[{TODAY}] {title} -> 판매지수: {sales_index:,}")

        records.append(
            {
                "date": TODAY,
                "book_id": str(book_id),
                "title": title,
                "author": author,
                "publisher": publisher,
                "pub_date": pub_date,
                "price": price,
                "sales_index": sales_index,
                "link": link,
            }
        )
        time.sleep(1.5)  # 서버 부하 방지 대기

    return pd.DataFrame(records)


def save_data(new_df):
    """오늘 수집한 데이터를 기존 CSV 파일에 이어서 저장합니다."""
    os.makedirs(DATA_DIR, exist_ok=True)

    if os.path.exists(CSV_PATH):
        old_df = pd.read_csv(CSV_PATH, dtype={"book_id": str})
        # 같은 날짜에 같은 책이 중복 저장되지 않도록 제거 후 합치기
        combined = pd.concat([old_df, new_df], ignore_index=True)
        combined = combined.drop_duplicates(subset=["date", "book_id"], keep="last")
    else:
        combined = new_df

    combined.to_csv(CSV_PATH, index=False, encoding="utf-8-sig")
    print(f"저장 완료: {CSV_PATH} (총 {len(combined)}행)")


if __name__ == "__main__":
    print(f"YES24 SQLD 수험서 크롤링 시작 ({TODAY})")
    df_today = crawl_yes24_sqld(max_books=20)
    if not df_today.empty:
        save_data(df_today)
    else:
        print("수집된 데이터가 없습니다.")