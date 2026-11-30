"""테스트 공용 부트스트랩: src/ 를 import 경로에 추가하고 공통 헬퍼를 제공한다.

사용처: 모든 tests/test_*.py 가 맨 위에서 ``import _bootstrap`` 한다.
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from libraryhub.db.connection import connect  # noqa: E402
from libraryhub.service import book_service, member_service  # noqa: E402

BASE = date(2026, 1, 1)  # 테스트 기준일 (고정해서 결과를 결정적으로 만든다)


def make_db():
    """메모리 DB 를 만들고 도서 2종(재고 1권/3권), 회원 2명을 넣는다.

    반환값: (conn, 도서1(재고1), 도서2(재고3), 회원1, 회원2).
    """
    conn = connect(":memory:")
    b1 = book_service.add_book(conn, "111", "한 권뿐인 책", "저자A", copies=1, today=BASE)
    b2 = book_service.add_book(conn, "222", "여러 권 책", "저자B", copies=3, today=BASE)
    m1 = member_service.add_member(conn, "회원1", "010-0000-0001", BASE)
    m2 = member_service.add_member(conn, "회원2", "010-0000-0002", BASE)
    return conn, b1, b2, m1, m2
