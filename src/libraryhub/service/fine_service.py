"""연체료 서비스 모듈.

목적: 연체료 기록 생성, 미납 합계 조회, 납부 처리, 연체 중인 대출 목록 조회를 담당한다.
역할: 연체료 금액 계산 규칙은 policy.calc_fine 에 위임하고, 여기서는 DB 반영만 한다.
사용처: libraryhub.service.loan_service(반납 시 생성/대출 시 미납 확인), libraryhub.cli, tests.
"""

import sqlite3
from datetime import date
from typing import List, Optional, Tuple

from .. import policy
from ..errors import NotFoundError, RuleViolationError
from ..models import Fine, Loan


def create_fine(conn: sqlite3.Connection, loan_id: int, member_id: int,
                overdue_days: int, today: date) -> Fine:
    """연체료 행을 만든다. (트랜잭션은 호출자가 관리) (FR-014)

    인자: conn, loan_id, member_id, overdue_days(1 이상), today(발생일).
    반환값: 생성된 Fine.
    """
    # 요율은 정책 모듈에서 계산하되 발생 금액은 레코드로 저장한다. 정책이 나중에 바뀌어도 이미 확정된 미납 합계는 같은 값이다.
    amount = policy.calc_fine(overdue_days)
    cur = conn.execute(
        "INSERT INTO fines (loan_id, member_id, overdue_days, amount, paid, created_at)"
        " VALUES (?, ?, ?, ?, 0, ?)",
        (loan_id, member_id, overdue_days, amount, today.isoformat()),
    )
    return get_fine(conn, cur.lastrowid)


def get_fine(conn: sqlite3.Connection, fine_id: int) -> Fine:
    """연체료 1건 조회. 인자: conn, fine_id. 반환값: Fine. 예외: NotFoundError."""
    row = conn.execute("SELECT * FROM fines WHERE id = ?", (fine_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"연체료를 찾을 수 없습니다: id={fine_id}")
    return Fine.from_row(row)


def unpaid_total(conn: sqlite3.Connection, member_id: int) -> int:
    """회원의 미납 연체료 합계(원)를 구한다. (FR-015)

    인자: conn, member_id. 반환값: 합계 정수(없으면 0).
    """
    # COALESCE : 행이 없으면 SUM 이 NULL 이므로 0 으로 바꿔 준다.
    return conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM fines WHERE member_id = ? AND paid = 0",
        (member_id,),
    ).fetchone()[0]


def pay_fine(conn: sqlite3.Connection, fine_id: int,
             today: Optional[date] = None) -> Fine:
    """연체료를 납부 처리한다. (FR-014)

    인자: conn, fine_id, today(납부일, 테스트용).
    반환값: 납부 완료된 Fine.
    예외: NotFoundError - 없는 연체료, RuleViolationError - 이미 납부됨.
    """
    fine = get_fine(conn, fine_id)
    if fine.paid:
        raise RuleViolationError("이미 납부된 연체료입니다.")
    with conn:
        conn.execute("UPDATE fines SET paid = 1, paid_at = ? WHERE id = ?",
                     ((today or date.today()).isoformat(), fine_id))
    return get_fine(conn, fine_id)


def list_fines(conn: sqlite3.Connection, member_id: Optional[int] = None,
               unpaid_only: bool = False) -> List[Fine]:
    """연체료 목록 조회.

    인자: member_id(없으면 전체), unpaid_only(True 면 미납만).
    반환값: Fine 리스트(id 순).
    """
    sql = "SELECT * FROM fines WHERE 1=1"
    params: list = []
    if member_id is not None:
        sql += " AND member_id = ?"
        params.append(member_id)
    if unpaid_only:
        sql += " AND paid = 0"
    sql += " ORDER BY id"
    return [Fine.from_row(r) for r in conn.execute(sql, params).fetchall()]


def list_overdue_loans(conn: sqlite3.Connection,
                       today: date) -> List[Tuple[Loan, int, int]]:
    """기준일 현재 연체 중인(미반납 + 기한 초과) 대출 목록과 예상 연체료를 구한다. (FR-019)

    인자: conn, today(기준일).
    반환값: (Loan, 연체일수, 예상 연체료) 튜플 리스트. 연체일수 큰 순.
    """
    # ISO 문자열은 사전순 비교가 곧 날짜순 비교이므로 SQL 에서 바로 비교할 수 있다.
    rows = conn.execute(
        "SELECT * FROM loans WHERE status = 'ACTIVE' AND due_date < ? ORDER BY due_date, id",
        (today.isoformat(),),
    ).fetchall()
    result = []
    for row in rows:
        loan = Loan.from_row(row)
        days = policy.calc_overdue_days(policy.parse_date(loan.due_date), today)
        result.append((loan, days, policy.calc_fine(days)))
    return result
