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

# ★ 모니터링하고 싶은 IT 자격증 키워드를 여기에 자유롭게 추가/수정하세요!
KEYWORDS = ["SQLD", "정보처리기사", "ADsP"]
MAX_BOOKS_PER_KEYWORD = 10  # 키워드당 상위 몇 권까지 수집할지 설정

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


def get_sales_index(book_url):
    """도서 상세 페이지에서 판매지수(숫자)만 추출합니다."""
    try:
        res = requests.get(book_url, headers=HEADERS, timeout=10)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")

        sell_tag = soup.select_one("span.gd_sellNum")
        if sell_tag:
            text = sell_tag.get_text(strip=True)
            match = re.search(r"판매지수\s*([\d,]+)", text)
            if match:
                return int(match.group(1).replace(",", ""))
    except Exception as e:
        print(f"판매지수 추출 실패 ({book_url}): {e}")
    return 0


def crawl_keyword(keyword, max_books=10):
    """특정 키워드로 검색해 상위 도서 정보를 수집합니다."""
    search_url = f"https://www.yes24.com/Product/Search?domain=ALL&query={keyword}&page=1"
    res = requests.get(search_url, headers=HEADERS, timeout=10)
    print(f"\n[{keyword}] HTTP 상태코드: {res.status_code}, 응답 길이: {len(res.text)}")

    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    # 여러 가지 가능한 HTML 선택자를 순서대로 시도
    items = []
    for selector in ["#yesSchList > li", "ul.yesSchList > li", "div.itemUnit", "li[data-goods-no]"]:
        found = soup.select(selector)
        if found:
            items = found
            print(f"[{keyword}] 성공한 선택자: '{selector}' ({len(items)}개)")
            break

    # 그래도 0개라면 원인 파악용 정보 출력
    if not items:
        page_title = soup.title.get_text(strip=True) if soup.title else "제목 없음"
        print(f"[{keyword}] 검색된 아이템 수: 0 (페이지 제목: {page_title})")
        print(f"[{keyword}] 응답 앞부분: {res.text[:400].replace(chr(10), ' ')}")
        return []

    records = []
    for item in items[:max_books]:
        title_tag = item.select_one("a.gd_name")
        if not title_tag:
            continue

        title = title_tag.get_text(strip=True)
        href = title_tag.get("href", "")
        link = "https://www.yes24.com" + href if href.startswith("/") else href

        id_match = re.search(r"/Goods/(\d+)", link)
        book_id = id_match.group(1) if id_match else title

        auth_tag = item.select_one("span.authPub.info_auth")
        author = auth_tag.get_text(strip=True) if auth_tag else "-"

        pub_tag = item.select_one("span.authPub.info_pub")
        publisher = pub_tag.get_text(strip=True) if pub_tag else "-"

        date_tag = item.select_one("span.authPub.info_date")
        pub_date = date_tag.get_text(strip=True) if date_tag else "-"

        price_tag = item.select_one("strong.txt_num > em.yes_b")
        price = price_tag.get_text(strip=True) if price_tag else "-"

        sales_index = get_sales_index(link)
        print(f"  - {title} -> 판매지수: {sales_index:,}")

        records.append(
            {
                "date": TODAY,
                "keyword": keyword,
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
        time.sleep(1.5)

    return records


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
    print(f"YES24 IT 수험서 크롤링 시작 ({TODAY})")
    all_records = []

    for kw in KEYWORDS:
        try:
            all_records.extend(crawl_keyword(kw, max_books=MAX_BOOKS_PER_KEYWORD))
        except Exception as e:
            print(f"[{kw}] 수집 중 오류 발생: {e}")

    if all_records:
        df_today = pd.DataFrame(all_records)
        save_data(df_today)
    else:
        print("수집된 데이터가 없습니다.")
