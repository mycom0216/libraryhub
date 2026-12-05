"""도서 서비스 모듈.

목적: 도서 등록, 조회, 검색 로직을 제공한다.
역할: 입력 검증 + SQL 실행을 담당하며 CLI 는 이 함수들만 호출한다.
사용처: libraryhub.cli, libraryhub.seed, tests.
"""

import sqlite3
from datetime import date
from typing import List, Optional

from ..errors import NotFoundError, RuleViolationError, ValidationError
from ..models import Book


def add_book(conn: sqlite3.Connection, isbn: str, title: str, author: str,
             publisher: str = "", category: str = "기타", copies: int = 1,
             today: Optional[date] = None) -> Book:
    """도서를 등록한다. (FR-001)

    인자:
        conn: DB 연결.
        isbn: ISBN(고유). title/author: 필수. publisher/category: 선택.
        copies: 보유 권수(1 이상). 등록 직후에는 전부 대출 가능 상태가 된다.
        today: 등록일(테스트용 주입). None 이면 오늘.
    반환값: 저장된 Book.
    예외: ValidationError - 필수값 누락/권수 오류, RuleViolationError - ISBN 중복.
    """
    isbn, title, author = isbn.strip(), title.strip(), author.strip()
    if not isbn or not title or not author:
        raise ValidationError("ISBN, 제목, 저자는 필수입니다.")
    if copies < 1:
        raise ValidationError("보유 권수는 1 이상이어야 합니다.")
    created = (today or date.today()).isoformat()
    try:
        with conn:  # 성공하면 commit, 예외면 rollback
            cur = conn.execute(
                "INSERT INTO books (isbn, title, author, publisher, category,"
                " total_copies, available_copies, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (isbn, title, author, publisher.strip(), category.strip() or "기타",
                 copies, copies, created),
            )
    except sqlite3.IntegrityError:
        # isbn UNIQUE 제약 위반 -> 사용자에게 의미 있는 메시지로 바꿔 준다.
        raise RuleViolationError(f"이미 등록된 ISBN 입니다: {isbn}")
    return get_book(conn, cur.lastrowid)


def get_book(conn: sqlite3.Connection, book_id: int) -> Book:
    """도서 1건을 조회한다.

    인자: conn, book_id. 반환값: Book. 예외: NotFoundError - 없는 도서.
    """
    row = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"도서를 찾을 수 없습니다: id={book_id}")
    return Book.from_row(row)


def search_books(conn: sqlite3.Connection, keyword: str = "",
                 category: Optional[str] = None,
                 only_available: bool = False) -> List[Book]:
    """제목/저자/ISBN 부분 일치로 도서를 검색한다. (FR-002)

    인자:
        keyword: 검색어. 빈 문자열이면 전체.
        category: 지정하면 해당 분류만.
        only_available: True 면 대출 가능(재고>0)한 책만.
    반환값: 제목순 Book 리스트.
    """
    sql = "SELECT * FROM books WHERE 1=1"  # 1=1 : 조건을 AND 로 이어 붙이기 쉽게 하는 관용구
    params: list = []
    if keyword.strip():
        like = f"%{keyword.strip()}%"
        sql += " AND (title LIKE ? OR author LIKE ? OR isbn LIKE ?)"
        params += [like, like, like]
    if category:
        sql += " AND category = ?"
        params.append(category)
    # 검색에서는 전체 실물 재고가 남은 책을 보여 준다. 회원별로 실제 빌릴 수 있는지는 예약 몫을 반영하는 대출 서비스에서 다시 결정한다.
    if only_available:
        sql += " AND available_copies > 0"
    sql += " ORDER BY title, id"
    # 값은 반드시 ? 바인딩으로 넘겨 SQL 인젝션을 막는다.
    return [Book.from_row(r) for r in conn.execute(sql, params).fetchall()]
