"""대출 서비스 모듈 (핵심 비즈니스 로직).

목적: 대출, 반납, 연장, 대출 현황 조회를 처리한다.
역할: 여러 테이블(books, loans, reservations, fines)을 한 트랜잭션으로 함께 갱신해
      재고/예약/연체료의 정합성을 유지한다.
사용처: libraryhub.cli, tests.
"""

import sqlite3
from datetime import date, timedelta
from typing import List, Optional, Tuple

from .. import policy
from ..errors import NotFoundError, RuleViolationError
from ..models import Fine, Loan
from . import book_service, fine_service, member_service, reservation_service


def get_loan(conn: sqlite3.Connection, loan_id: int) -> Loan:
    """대출 1건 조회. 인자: conn, loan_id. 반환값: Loan. 예외: NotFoundError."""
    row = conn.execute("SELECT * FROM loans WHERE id = ?", (loan_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"대출 내역을 찾을 수 없습니다: id={loan_id}")
    return Loan.from_row(row)


def count_active_loans(conn: sqlite3.Connection, member_id: int) -> int:
    """회원의 현재 대출 중인 권수를 센다. 인자: conn, member_id. 반환값: 정수."""
    return conn.execute(
        "SELECT COUNT(*) FROM loans WHERE member_id = ? AND status = 'ACTIVE'",
        (member_id,),
    ).fetchone()[0]


# 날짜를 인자로 주입하면 동일한 대출·반납 기한 경계를 재현할 수 있다. 입력이 없을 때만 시스템 날짜를 사용한다.
def borrow(conn: sqlite3.Connection, member_id: int, book_id: int,
           today: Optional[date] = None) -> Loan:
    """도서를 대출한다. (FR-006 ~ FR-009, FR-015, FR-018)

    검증 순서(싼 검사 먼저, 실패 이유를 명확히 하기 위한 순서):
      1) 회원 존재/정지 여부  2) 미납 연체료  3) 5권 한도  4) 중복 대출  5) 재고
    인자: conn, member_id, book_id, today(대출일, 테스트용).
    반환값: 생성된 Loan.
    예외: NotFoundError, RuleViolationError (위 검증 실패 시).
    """
    today = today or date.today()
    member = member_service.require_active(conn, member_id)
    book = book_service.get_book(conn, book_id)

    # 미납 연체료가 있으면 대출을 막는다 (연체료 납부를 유도).
    owed = fine_service.unpaid_total(conn, member_id)
    if owed > 0:
        raise RuleViolationError(f"미납 연체료 {owed}원이 있어 대출할 수 없습니다.")

    # 회원당 동시 대출 최대 5권
    if count_active_loans(conn, member_id) >= policy.MAX_ACTIVE_LOANS:
        raise RuleViolationError(
            f"대출 한도({policy.MAX_ACTIVE_LOANS}권)를 초과했습니다.")

    # 같은 책을 중복으로 빌리는 것을 막는다 (한 권이 두 번 묶이는 것 방지)
    dup = conn.execute(
        "SELECT 1 FROM loans WHERE member_id = ? AND book_id = ? AND status = 'ACTIVE'",
        (member_id, book_id),
    ).fetchone()
    if dup:
        raise RuleViolationError(f"이미 대출 중인 도서입니다: {book.title}")

    # 재고 확인: 다른 사람의 READY 예약분은 제외하고 계산한다.
    if reservation_service.free_copies_for(conn, book_id, member_id) <= 0:
        raise RuleViolationError(
            f"대출 가능한 재고가 없습니다: {book.title} (예약을 이용하세요)")

    due = policy.calc_due_date(today)
    # with conn : 아래 3개 SQL 이 모두 성공해야 commit, 하나라도 실패하면 전부 rollback
    with conn:
        cur = conn.execute(
            "INSERT INTO loans (book_id, member_id, loaned_at, due_date, status)"
            " VALUES (?, ?, ?, ?, 'ACTIVE')",
            (book_id, member_id, today.isoformat(), due.isoformat()),
        )
        # available_copies > 0 조건을 UPDATE 에도 넣어 동시성 상황의 음수 재고를 방어한다.
        updated = conn.execute(
            "UPDATE books SET available_copies = available_copies - 1"
            " WHERE id = ? AND available_copies > 0", (book_id,)).rowcount
        # 대출 행을 이미 삽입했더라도 재고 차감 실패 시 예외로 with 블록을 나간다. 앞선 삽입도 함께 롤백된다.
        if updated == 0:
            raise RuleViolationError("재고 차감에 실패했습니다.")
        # 예약해 두었던 책을 빌린 것이므로 예약을 이행 완료 처리
        reservation_service.fulfill(conn, member_id, book_id)
    return get_loan(conn, cur.lastrowid)


# 반납은 대출 상태를 종료하는 동시에 도서 쪽에서 다시 대출 가능한 수량을 바꾸는 흐름입니다.
# 같은 대출을 두 번 반납했을 때 재고가 두 번 늘지 않는지가 핵심 확인 사례입니다.
def return_book(conn: sqlite3.Connection, loan_id: int,
                today: Optional[date] = None) -> Tuple[Loan, Optional[Fine]]:
    """도서를 반납한다. 연체면 연체료를 만들고, 예약 대기자를 승격한다. (FR-010, FR-013, FR-014, FR-017)

    인자: conn, loan_id, today(반납일, 테스트용).
    반환값: (갱신된 Loan, 연체료 Fine 또는 None).
    예외: NotFoundError - 없는 대출, RuleViolationError - 이미 반납된 대출.
    """
    today = today or date.today()
    loan = get_loan(conn, loan_id)
    if loan.status != "ACTIVE":
        raise RuleViolationError("이미 반납된 대출입니다.")

    overdue_days = policy.calc_overdue_days(policy.parse_date(loan.due_date), today)
    fine: Optional[Fine] = None
    with conn:
        conn.execute(
            "UPDATE loans SET returned_at = ?, status = 'RETURNED' WHERE id = ?",
            (today.isoformat(), loan_id))
        conn.execute(
            "UPDATE books SET available_copies = available_copies + 1 WHERE id = ?",
            (loan.book_id,))
        # 연체료를 조회 시점에 다시 계산해 저장하지 않는다. 반납 트랜잭션에서 그 시점의 일수와 금액으로 1건을 확정한다.
        if overdue_days > 0:  # 0일이면 연체가 아니므로 연체료 행을 만들지 않는다.
            fine = fine_service.create_fine(conn, loan_id, loan.member_id,
                                            overdue_days, today)
        # 재고가 생겼으니 예약 대기 1순위를 READY 로 올린다.
        reservation_service.promote_next(conn, loan.book_id)
    return get_loan(conn, loan_id), fine


def extend(conn: sqlite3.Connection, loan_id: int,
           today: Optional[date] = None) -> Loan:
    """대출 기간을 연장한다(1회, +7일). (FR-011, FR-012)

    연장 불가 조건: 이미 반납됨 / 연장 횟수 소진 / 이미 연체 / 다른 회원의 예약 대기.
    인자: conn, loan_id, today(기준일, 테스트용).
    반환값: 갱신된 Loan.
    예외: NotFoundError, RuleViolationError.
    """
    today = today or date.today()
    loan = get_loan(conn, loan_id)
    if loan.status != "ACTIVE":
        raise RuleViolationError("이미 반납된 대출은 연장할 수 없습니다.")
    if loan.extend_count >= policy.MAX_EXTENSIONS:
        raise RuleViolationError(
            f"연장은 {policy.MAX_EXTENSIONS}회만 가능합니다.")
    due = policy.parse_date(loan.due_date)
    if policy.calc_overdue_days(due, today) > 0:
        raise RuleViolationError("연체 중인 도서는 연장할 수 없습니다. 먼저 반납하세요.")
    if reservation_service.has_other_waiting(conn, loan.book_id, loan.member_id):
        raise RuleViolationError("다른 회원이 예약 중인 도서는 연장할 수 없습니다.")

    new_due = due + timedelta(days=policy.EXTEND_DAYS)  # 기존 만기일 기준으로 연장
    with conn:
        conn.execute(
            "UPDATE loans SET due_date = ?, extend_count = extend_count + 1 WHERE id = ?",
            (new_due.isoformat(), loan_id))
    return get_loan(conn, loan_id)


def list_loans(conn: sqlite3.Connection, member_id: Optional[int] = None,
               active_only: bool = True) -> List[Loan]:
    """대출 목록 조회. (FR-021)

    인자: member_id(없으면 전체), active_only(True 면 대출 중만).
    반환값: Loan 리스트(id 순).
    """
    sql = "SELECT * FROM loans WHERE 1=1"
    params: list = []
    if member_id is not None:
        sql += " AND member_id = ?"
        params.append(member_id)
    if active_only:
        sql += " AND status = 'ACTIVE'"
    sql += " ORDER BY id"
    return [Loan.from_row(r) for r in conn.execute(sql, params).fetchall()]
