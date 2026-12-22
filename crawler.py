import os
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import pandas as pd
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

# 한국 시간(KST) 기준 오늘 날짜
KST = timezone(timedelta(hours=9))
TODAY = datetime.now(KST).strftime("%Y-%m-%d")

# ★ 모니터링할 IT 자격증 키워드를 여기에 자유롭게 추가/수정하세요!
KEYWORDS = ["SQLD", "SQL개발자", "정보처리기사", "ADsP", "컴퓨터활용능력", "리눅스마스터"]
MAX_BOOKS_PER_KEYWORD = 30  # 키워드당 수집할 최대 도서 수 (2페이지 이상 자동 이동)
MAX_PAGES = 3  # 키워드당 최대 탐색할 검색 결과 페이지 수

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
        res = requests.get(book_url, headers=HEADERS, timeout=15)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")

        sell_tag = soup.select_one("span.gd_sellNum")
        if sell_tag:
            text = sell_tag.get_text(" ", strip=True)
            match = re.search(r"판매지수\s*([\d,]+)", text)
            if match:
                return int(match.group(1).replace(",", ""))
    except Exception as e:
        print(f"    판매지수 추출 실패 ({book_url}): {e}")
    return 0


def crawl_keyword_with_playwright(page, keyword, max_books=30, max_pages=3):
    """Playwright 브라우저로 YES24 검색 결과를 여러 페이지 넘겨가며 수집합니다."""
    encoded_kw = quote(keyword)
    records = []
    seen_ids = set()

    for page_num in range(1, max_pages + 1):
        if len(records) >= max_books:
            break

        # 1차 시도: domain=BOOK, 0건이면 2차로 domain=ALL 자동 재시도
        items = []
        for domain in ["BOOK", "ALL"]:
            search_url = (
                f"https://www.yes24.com/Product/Search"
                f"?domain={domain}&query={encoded_kw}&page={page_num}"
            )
            print(f"\n[{keyword}] {page_num}페이지 접속 ({domain}): {search_url}")

            page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
            # 검색 리스트 요소가 실제로 나타날 때까지 최대 10초 대기
            try:
                page.wait_for_selector("#yesSchList > li, div.itemUnit", timeout=10000)
            except Exception:
                page.wait_for_timeout(3000)

            html = page.content()
            soup = BeautifulSoup(html, "html.parser")

            for selector in ["#yesSchList > li", "ul.yesSchList > li", "div.itemUnit"]:
                found = soup.select(selector)
                if found:
                    items = found
                    print(
                        f"[{keyword}] {page_num}페이지 ({domain}) - '{selector}'로 {len(items)}개 발견"
                    )
                    break

            if items:
                break
            else:
                page_title = soup.title.get_text(strip=True) if soup.title else "제목 없음"
                print(
                    f"[{keyword}] ({domain}) 결과 없음 - 페이지 제목: {page_title}, 현재 URL: {page.url}"
                )

        if not items:
            print(f"[{keyword}] {page_num}페이지에 더 이상 검색 결과가 없어 종료합니다.")
            break

        for item in items:
            if len(records) >= max_books:
                break

            title_tag = item.select_one("a.gd_name")
            if not title_tag:
                continue

            title = title_tag.get_text(strip=True)
            href = title_tag.get("href", "")
            link = "https://www.yes24.com" + href if href.startswith("/") else href

            id_match = re.search(r"/Goods/(\d+)", link)
            book_id = str(id_match.group(1)) if id_match else title

            # 페이지 간 중복 도서 방지
            if book_id in seen_ids:
                continue
            seen_ids.add(book_id)

            auth_tag = item.select_one("span.authPub.info_auth")
            author = auth_tag.get_text(" ", strip=True) if auth_tag else "-"

            pub_tag = item.select_one("span.authPub.info_pub")
            publisher = pub_tag.get_text(strip=True) if pub_tag else "-"

            date_tag = item.select_one("span.authPub.info_date")
            pub_date = date_tag.get_text(strip=True) if date_tag else "-"

            price_tag = item.select_one("strong.txt_num > em.yes_b")
            price = price_tag.get_text(strip=True) if price_tag else "-"

            sales_index = get_sales_index(link)
            print(
                f"  - ({len(records) + 1}/{max_books}) [{book_id}] {title} -> 판매지수: {sales_index:,}"
            )

            records.append(
                {
                    "date": TODAY,
                    "keyword": keyword,
                    "book_id": book_id,
                    "title": title,
                    "author": author,
                    "publisher": publisher,
                    "pub_date": pub_date,
                    "price": price,
                    "sales_index": sales_index,
                    "link": link,
                }
            )
            time.sleep(0.7)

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
    print(f"YES24 IT 수험서 Playwright 다중 페이지 크롤링 시작 ({TODAY})")
    all_records = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=HEADERS["User-Agent"],
            locale="ko-KR",
            timezone_id="Asia/Seoul",
        )
        page = context.new_page()

        # ★ 추가: 첫 키워드(SQLD) 누락 방지를 위한 YES24 메인 페이지 워밍업 (쿠키/세션 확보)
        try:
            print("YES24 메인 페이지 접속 (세션 워밍업 중...)")
            page.goto("https://www.yes24.com", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)
        except Exception as e:
            print(f"워밍업 접속 경고: {e}")

        for kw in KEYWORDS:
            try:
                all_records.extend(
                    crawl_keyword_with_playwright(
                        page,
                        kw,
                        max_books=MAX_BOOKS_PER_KEYWORD,
                        max_pages=MAX_PAGES,
                    )
                )
            except Exception as e:
                print(f"[{kw}] 수집 중 오류 발생: {e}")

        browser.close()

    if all_records:
        df_today = pd.DataFrame(all_records)
        save_data(df_today)
    else:
        print("수집된 데이터가 없습니다.")
