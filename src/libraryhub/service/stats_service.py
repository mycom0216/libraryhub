"""통계 서비스 모듈.

목적: 인기 도서(대출 횟수 상위) 통계를 제공한다.
역할: loans 와 books 를 JOIN/GROUP BY 로 집계한다.
사용처: libraryhub.cli, tests.
"""

import sqlite3
from datetime import date, timedelta
from typing import List, Optional, Tuple

from ..errors import ValidationError
from ..models import Book


def popular_books(conn: sqlite3.Connection, limit: int = 5,
                  since_days: Optional[int] = None,
                  today: Optional[date] = None) -> List[Tuple[Book, int]]:
    """대출 횟수가 많은 순으로 인기 도서를 구한다. (FR-020)

    인자:
        limit: 상위 몇 권까지(1 이상).
        since_days: 지정하면 최근 N일 안의 대출만 집계.
        today: 기준일(테스트용).
    반환값: (Book, 대출횟수) 리스트. 동률이면 제목순.
    예외: ValidationError - limit/since_days 가 1 미만일 때.
    """
    if limit < 1:
        raise ValidationError("limit 은 1 이상이어야 합니다.")
    sql = ("SELECT b.*, COUNT(l.id) AS loan_count FROM books b"
           " JOIN loans l ON l.book_id = b.id")  # 대출 이력이 없는 책은 제외(INNER JOIN)
    params: list = []
    if since_days is not None:
        if since_days < 1:
            raise ValidationError("since_days 는 1 이상이어야 합니다.")
        since = (today or date.today()) - timedelta(days=since_days)
        sql += " WHERE l.loaned_at >= ?"
        params.append(since.isoformat())
    # 집계 후 정렬: 횟수 내림차순 -> 제목 오름차순(동률 시 결과가 항상 같도록)
    sql += " GROUP BY b.id ORDER BY loan_count DESC, b.title LIMIT ?"
    params.append(limit)
    return [(Book.from_row(r), r["loan_count"])
            for r in conn.execute(sql, params).fetchall()]
