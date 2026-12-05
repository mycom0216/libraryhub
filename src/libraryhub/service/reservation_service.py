"""예약 서비스 모듈.

목적: 재고가 없는 책의 예약 등록/취소, 반납 시 예약 대기자 승격(READY) 처리를 담당한다.
역할: 예약 상태 흐름 WAITING -> READY -> FULFILLED (또는 CANCELLED) 를 관리한다.
      READY 는 "내 차례가 되어 한 권이 따로 잡혀 있는 상태"를 의미한다.
사용처: libraryhub.service.loan_service(반납/대출/연장), libraryhub.cli, tests.
"""

import sqlite3
from datetime import date
from typing import List, Optional

from ..errors import NotFoundError, RuleViolationError
from ..models import Reservation
from . import book_service, member_service


def free_copies_for(conn: sqlite3.Connection, book_id: int, member_id: int) -> int:
    """특정 회원이 지금 바로 빌릴 수 있는 권수를 계산한다.

    인자: conn, book_id, member_id.
    반환값: available - (다른 사람 몫으로 잡힌 READY 수). 음수는 0 으로 보정.
    이유: READY 예약자의 책을 다른 사람이 가로채면 예약의 의미가 없어지기 때문이다.
    """
    book = book_service.get_book(conn, book_id)
    # 실물 재고에는 예약자 몫도 들어 있다. 이 회원 자신의 READY 예약은 대출 가능 수량에서 빼지 않는다.
    ready_others = conn.execute(
        "SELECT COUNT(*) FROM reservations"
        " WHERE book_id = ? AND status = 'READY' AND member_id != ?",
        (book_id, member_id),
    ).fetchone()[0]
    return max(0, book.available_copies - ready_others)


def reserve(conn: sqlite3.Connection, member_id: int, book_id: int,
            today: Optional[date] = None) -> Reservation:
    """예약을 등록한다. (FR-016)

    인자: conn, member_id, book_id, today(예약일, 테스트용).
    반환값: 새 Reservation(상태 WAITING).
    예외:
        NotFoundError - 없는 회원/도서.
        RuleViolationError - 정지 회원 / 바로 빌릴 수 있는 책 / 이미 대출 중 / 중복 예약.
    """
    member_service.require_active(conn, member_id)
    book_service.get_book(conn, book_id)

    # 재고가 있으면 예약이 아니라 대출을 해야 한다.
    if free_copies_for(conn, book_id, member_id) > 0:
        raise RuleViolationError("대출 가능한 재고가 있어 예약할 수 없습니다. 바로 대출하세요.")

    # 내가 이미 빌린 책을 또 예약하는 것은 의미가 없다.
    borrowing = conn.execute(
        "SELECT 1 FROM loans WHERE book_id = ? AND member_id = ? AND status = 'ACTIVE'",
        (book_id, member_id),
    ).fetchone()
    if borrowing:
        raise RuleViolationError("이미 대출 중인 도서는 예약할 수 없습니다.")

    # 같은 책에 살아있는(WAITING/READY) 예약이 이미 있으면 중복이다.
    dup = conn.execute(
        "SELECT 1 FROM reservations"
        " WHERE book_id = ? AND member_id = ? AND status IN ('WAITING', 'READY')",
        (book_id, member_id),
    ).fetchone()
    if dup:
        raise RuleViolationError("이미 예약한 도서입니다.")

    with conn:
        cur = conn.execute(
            "INSERT INTO reservations (book_id, member_id, reserved_at, status)"
            " VALUES (?, ?, ?, 'WAITING')",
            (book_id, member_id, (today or date.today()).isoformat()),
        )
    return get_reservation(conn, cur.lastrowid)


def get_reservation(conn: sqlite3.Connection, reservation_id: int) -> Reservation:
    """예약 1건 조회. 인자: conn, reservation_id. 반환값: Reservation. 예외: NotFoundError."""
    row = conn.execute("SELECT * FROM reservations WHERE id = ?",
                       (reservation_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"예약을 찾을 수 없습니다: id={reservation_id}")
    return Reservation.from_row(row)


def cancel(conn: sqlite3.Connection, reservation_id: int) -> Reservation:
    """예약을 취소한다. READY 였다면 다음 대기자에게 순번을 넘긴다. (FR-017)

    인자: conn, reservation_id. 반환값: 취소된 Reservation.
    예외: NotFoundError - 없는 예약, RuleViolationError - 이미 이행/취소된 예약.
    """
    resv = get_reservation(conn, reservation_id)
    if resv.status not in ("WAITING", "READY"):
        raise RuleViolationError(f"취소할 수 없는 상태의 예약입니다: {resv.status}")
    with conn:
        conn.execute("UPDATE reservations SET status = 'CANCELLED' WHERE id = ?",
                     (reservation_id,))
        if resv.status == "READY":
            # 잡아 둔 한 권이 풀렸으므로 다음 대기자를 승격시킨다.
            promote_next(conn, resv.book_id)
    return get_reservation(conn, reservation_id)


# 반납 또는 준비 완료 예약 취소가 한 권을 풀었을 때 호출한다. 대기열의 가장 오래된 건 하나를 READY로 옮긴다.
def promote_next(conn: sqlite3.Connection, book_id: int) -> Optional[Reservation]:
    """대기 1순위 예약을 READY 로 승격한다. (트랜잭션은 호출자가 관리) (FR-017)

    인자: conn, book_id.
    반환값: 승격된 Reservation, 승격할 대상/여유 재고가 없으면 None.
    규칙: 이미 READY 인 건수보다 대출 가능 재고가 많을 때만 승격한다.
    """
    book = book_service.get_book(conn, book_id)
    ready_cnt = conn.execute(
        "SELECT COUNT(*) FROM reservations WHERE book_id = ? AND status = 'READY'",
        (book_id,),
    ).fetchone()[0]
    if book.available_copies <= ready_cnt:
        return None  # 모든 여유 재고가 이미 다른 예약자 몫
    # 먼저 예약한 사람이 먼저(예약일, id 순) -> 선착순 공정성
    row = conn.execute(
        "SELECT * FROM reservations WHERE book_id = ? AND status = 'WAITING'"
        " ORDER BY reserved_at, id LIMIT 1",
        (book_id,),
    ).fetchone()
    if row is None:
        return None
    conn.execute("UPDATE reservations SET status = 'READY' WHERE id = ?", (row["id"],))
    return get_reservation(conn, row["id"])


# 대출과 예약 완료를 따로 커밋하지 않는다. 호출하는 대출 트랜잭션에 함께 들어가 재고 차감 실패 시 예약도 돌아간다.
def fulfill(conn: sqlite3.Connection, member_id: int, book_id: int) -> None:
    """회원이 책을 빌렸을 때 그 회원의 살아있는 예약을 FULFILLED 로 닫는다. (FR-018)

    인자: conn, member_id, book_id. 반환값: 없음. (트랜잭션은 호출자가 관리)
    """
    conn.execute(
        "UPDATE reservations SET status = 'FULFILLED'"
        " WHERE book_id = ? AND member_id = ? AND status IN ('WAITING', 'READY')",
        (book_id, member_id),
    )


def has_other_waiting(conn: sqlite3.Connection, book_id: int, member_id: int) -> bool:
    """다른 회원이 이 책을 기다리고 있는지 확인한다(연장 가능 여부 판단용).

    인자: conn, book_id, member_id(본인 제외). 반환값: 있으면 True.
    """
    row = conn.execute(
        "SELECT 1 FROM reservations WHERE book_id = ? AND member_id != ?"
        " AND status IN ('WAITING', 'READY') LIMIT 1",
        (book_id, member_id),
    ).fetchone()
    return row is not None


def list_reservations(conn: sqlite3.Connection, member_id: Optional[int] = None,
                      active_only: bool = True) -> List[Reservation]:
    """예약 목록 조회.

    인자: member_id(없으면 전체), active_only(True 면 WAITING/READY 만).
    반환값: Reservation 리스트(예약일 순).
    """
    sql = "SELECT * FROM reservations WHERE 1=1"
    params: list = []
    if member_id is not None:
        sql += " AND member_id = ?"
        params.append(member_id)
    if active_only:
        sql += " AND status IN ('WAITING', 'READY')"
    sql += " ORDER BY reserved_at, id"
    return [Reservation.from_row(r) for r in conn.execute(sql, params).fetchall()]
