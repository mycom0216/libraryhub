"""샘플 데이터 시드 모듈.

목적: data/ 폴더의 CSV(도서 8종, 회원 5명)를 DB 에 넣고, 시연용 대출 이력을 만든다.
역할: CLI 의 ``seed`` 명령이 호출한다. 서비스 함수를 그대로 사용하므로 실제 규칙이 적용된다.
사용처: libraryhub.cli.
"""

import csv
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from .service import book_service, loan_service, member_service

# 프로젝트 루트/data (이 파일 기준: src/libraryhub/seed.py -> parents[2] 가 루트)
DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def seed(conn: sqlite3.Connection, today: Optional[date] = None) -> str:
    """샘플 도서/회원/대출 이력을 입력한다.

    인자: conn - DB 연결, today - 기준일(None 이면 오늘).
    반환값: 결과 요약 문자열.
    동작: books 에 이미 데이터가 있으면 중복 입력을 피하려고 아무것도 하지 않는다.
    예외: FileNotFoundError - CSV 파일이 없을 때.
    """
    today = today or date.today()
    if conn.execute("SELECT COUNT(*) FROM books").fetchone()[0] > 0:
        return "이미 데이터가 있어 시드를 건너뜁니다."

    with open(DATA_DIR / "sample_books.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            book_service.add_book(conn, row["isbn"], row["title"], row["author"],
                                  row["publisher"], row["category"],
                                  int(row["copies"]), today=today)
    with open(DATA_DIR / "sample_members.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            member_service.add_member(conn, row["name"], row["phone"], today=today)

    # 시연용 대출 이력: 과거에 빌렸다가 제때 반납한 기록 (인기 도서 통계용)
    # (회원id, 도서id, 몇 일 전에 빌렸는지) - 도서 2(파이썬)와 1(채식주의자)이 인기
    history = [(1, 2, 40), (2, 2, 35), (3, 2, 30), (4, 1, 28), (1, 1, 25),
               (2, 3, 20), (5, 2, 18)]
    for member_id, book_id, days_ago in history:
        loaned = today - timedelta(days=days_ago)
        loan = loan_service.borrow(conn, member_id, book_id, loaned)
        loan_service.return_book(conn, loan.id, loaned + timedelta(days=7))

    # 현재 진행 중인 대출 2건: 하나는 이미 연체(20일 전 대출 -> 기한 6일 초과)
    loan_service.borrow(conn, 3, 4, today - timedelta(days=20))   # 어린 왕자 (연체)
    loan_service.borrow(conn, 4, 6, today - timedelta(days=3))    # 데미안 (정상)
    return "시드 완료: 도서 8종, 회원 5명, 대출 이력 9건"
