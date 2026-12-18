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

# ★ 모니터링할 IT 수험서 목록 (YES24 주소 끝부분의 숫자 상품번호를 넣으세요)
# 예: https://www.yes24.com/Product/Goods/12345678 -> "12345678"
TARGET_BOOKS = [
    # 형식: {"keyword": "자격증명", "book_id": "상품번호"}
    # 아래는 테스트용 예시이며, 원하시는 교재의 실제 YES24 상품번호로 자유롭게 교체하세요!
    {"keyword": "SQLD", "book_id": "124043812"},
    {"keyword": "ADsP", "book_id": "124124011"},
    {"keyword": "정보처리기사", "book_id": "124568623"},
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

DATA_DIR = "data"
CSV_PATH = os.path.join(DATA_DIR, "sales_history.csv")


def fetch_book_info(keyword, book_id):
    """YES24 도서 상세 페이지에서 도서명, 출판사, 판매가, 판매지수를 직접 가져옵니다."""
    url = f"https://www.yes24.com/Product/Goods/{book_id}"
    res = requests.get(url, headers=HEADERS, timeout=15)
    print(f"[{keyword} / {book_id}] 상태코드: {res.status_code}, 최종 URL: {res.url}")

    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    # 도서명
    title_tag = soup.select_one("h2.gd_name")
    if not title_tag:
        page_title = soup.title.get_text(strip=True) if soup.title else "제목 없음"
        print(f"  -> 도서명 태그 없음 (페이지 제목: {page_title})")
        return None
    title = title_tag.get_text(strip=True)

    # 저자
    auth_tag = soup.select_one("span.gd_auth")
    author = auth_tag.get_text(" ", strip=True) if auth_tag else "-"

    # 출판사
    pub_tag = soup.select_one("span.gd_pub")
    publisher = pub_tag.get_text(strip=True) if pub_tag else "-"

    # 출간일
    date_tag = soup.select_one("span.gd_date")
    pub_date = date_tag.get_text(strip=True) if date_tag else "-"

    # 판매가
    price_tag = soup.select_one("tr.accentRow em.yes_m") or soup.select_one("em.yes_m")
    price = price_tag.get_text(strip=True) if price_tag else "-"

    # 판매지수
    sales_index = 0
    sell_tag = soup.select_one("span.gd_sellNum")
    if sell_tag:
        text = sell_tag.get_text(" ", strip=True)
        match = re.search(r"판매지수\s*([\d,]+)", text)
        if match:
            sales_index = int(match.group(1).replace(",", ""))

    print(f"  -> {title} | 판매지수: {sales_index:,}")

    return {
        "date": TODAY,
        "keyword": keyword,
        "book_id": str(book_id),
        "title": title,
        "author": author,
        "publisher": publisher,
        "pub_date": pub_date,
        "price": price,
        "sales_index": sales_index,
        "link": url,
    }


def save_data(new_df):
    """오늘 수집한 데이터를 기존 CSV 파일에 이어서 저장합니다."""
    os.makedirs(DATA_DIR, exist_ok=True)

    if os.path.exists(CSV_PATH):
        old_df = pd.read_csv(CSV_PATH, dtype={"book_id": str})
        combined = pd.concat([old_df, new_df], ignore_index=True)
        combined = combined.drop_duplicates(
            subset=["date", "keyword", "book_id"], keep="last"
        )
    else:
        combined = new_df

    combined.to_csv(CSV_PATH, index=False, encoding="utf-8-sig")
    print(f"\n저장 완료: {CSV_PATH} (총 {len(combined)}행)")


if __name__ == "__main__":
    print(f"YES24 IT 수험서 상세 페이지 크롤링 시작 ({TODAY})")
    records = []

    for item in TARGET_BOOKS:
        try:
            data = fetch_book_info(item["keyword"], item["book_id"])
            if data:
                records.append(data)
        except Exception as e:
            print(f"[{item['keyword']} / {item['book_id']}] 오류 발생: {e}")
        time.sleep(1.5)

    if records:
        save_data(pd.DataFrame(records))
    else:
        print("수집된 데이터가 없습니다.")
