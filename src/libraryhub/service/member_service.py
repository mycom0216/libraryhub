"""회원 서비스 모듈.

목적: 회원 등록, 조회, 상태 변경 로직을 제공한다.
역할: 입력 검증 + SQL 실행. 대출 등 다른 서비스가 회원 존재/상태를 확인할 때도 쓴다.
사용처: libraryhub.cli, libraryhub.service.loan_service, libraryhub.seed, tests.
"""

import sqlite3
from datetime import date
from typing import List, Optional

from ..errors import NotFoundError, RuleViolationError, ValidationError
from ..models import Member

VALID_STATUS = ("ACTIVE", "SUSPENDED")


def add_member(conn: sqlite3.Connection, name: str, phone: str,
               today: Optional[date] = None) -> Member:
    """회원을 등록한다. (FR-003)

    인자: conn, name(필수), phone(필수, 고유), today(가입일, 테스트용).
    반환값: 저장된 Member.
    예외: ValidationError - 이름/전화번호 누락, RuleViolationError - 전화번호 중복.
    """
    name, phone = name.strip(), phone.strip()
    if not name or not phone:
        raise ValidationError("이름과 전화번호는 필수입니다.")
    joined = (today or date.today()).isoformat()
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO members (name, phone, joined_at) VALUES (?, ?, ?)",
                (name, phone, joined),
            )
    except sqlite3.IntegrityError:
        raise RuleViolationError(f"이미 등록된 전화번호입니다: {phone}")
    return get_member(conn, cur.lastrowid)


def get_member(conn: sqlite3.Connection, member_id: int) -> Member:
    """회원 1명을 조회한다. (FR-004)

    인자: conn, member_id. 반환값: Member. 예외: NotFoundError - 없는 회원.
    """
    row = conn.execute("SELECT * FROM members WHERE id = ?", (member_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"회원을 찾을 수 없습니다: id={member_id}")
    return Member.from_row(row)


def list_members(conn: sqlite3.Connection) -> List[Member]:
    """전체 회원을 id 순으로 조회한다. (FR-004)

    인자: conn. 반환값: Member 리스트.
    """
    rows = conn.execute("SELECT * FROM members ORDER BY id").fetchall()
    return [Member.from_row(r) for r in rows]


def set_status(conn: sqlite3.Connection, member_id: int, status: str) -> Member:
    """회원 상태를 변경한다(ACTIVE/SUSPENDED). (FR-005)

    인자: conn, member_id, status. 반환값: 변경된 Member.
    예외: ValidationError - 허용되지 않은 상태, NotFoundError - 없는 회원.
    """
    if status not in VALID_STATUS:
        raise ValidationError(f"상태는 {VALID_STATUS} 중 하나여야 합니다.")
    get_member(conn, member_id)  # 존재 확인 (없으면 NotFoundError)
    with conn:
        conn.execute("UPDATE members SET status = ? WHERE id = ?", (status, member_id))
    return get_member(conn, member_id)


def require_active(conn: sqlite3.Connection, member_id: int) -> Member:
    """대출/예약이 가능한(ACTIVE) 회원인지 확인하고 반환한다.

    인자: conn, member_id. 반환값: Member.
    예외: NotFoundError - 없는 회원, RuleViolationError - 정지된 회원.
    """
    member = get_member(conn, member_id)
    if member.status != "ACTIVE":
        raise RuleViolationError(f"이용이 정지된 회원입니다: {member.name}")
    return member
