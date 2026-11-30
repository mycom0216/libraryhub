"""도메인 모델(dataclass) 모듈.

목적: DB 행(sqlite3.Row)을 타입이 있는 파이썬 객체로 바꿔 서비스/CLI 에서 안전하게 쓴다.
역할: 테이블 5개(books, members, loans, reservations, fines)에 1:1 대응하는 dataclass 제공.
사용처: libraryhub.service.*, libraryhub.cli, tests.
"""

import sqlite3
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    """도서 (books 테이블)."""
    id: int
    isbn: str
    title: str
    author: str
    publisher: str
    category: str
    total_copies: int
    available_copies: int
    created_at: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Book":
        """sqlite3.Row 를 Book 으로 변환한다. 인자: row. 반환값: Book."""
        return cls(**{k: row[k] for k in cls.__dataclass_fields__})


@dataclass
class Member:
    """회원 (members 테이블)."""
    id: int
    name: str
    phone: str
    status: str
    joined_at: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Member":
        """sqlite3.Row 를 Member 로 변환한다. 인자: row. 반환값: Member."""
        return cls(**{k: row[k] for k in cls.__dataclass_fields__})


@dataclass
class Loan:
    """대출 (loans 테이블). returned_at 이 None 이면 대출 중."""
    id: int
    book_id: int
    member_id: int
    loaned_at: str
    due_date: str
    returned_at: Optional[str]
    extend_count: int
    status: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Loan":
        """sqlite3.Row 를 Loan 으로 변환한다. 인자: row. 반환값: Loan."""
        return cls(**{k: row[k] for k in cls.__dataclass_fields__})


@dataclass
class Reservation:
    """예약 (reservations 테이블)."""
    id: int
    book_id: int
    member_id: int
    reserved_at: str
    status: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Reservation":
        """sqlite3.Row 를 Reservation 으로 변환한다. 인자: row. 반환값: Reservation."""
        return cls(**{k: row[k] for k in cls.__dataclass_fields__})


@dataclass
class Fine:
    """연체료 (fines 테이블). paid 는 0/1 정수."""
    id: int
    loan_id: int
    member_id: int
    overdue_days: int
    amount: int
    paid: int
    created_at: str
    paid_at: Optional[str]

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Fine":
        """sqlite3.Row 를 Fine 으로 변환한다. 인자: row. 반환값: Fine."""
        return cls(**{k: row[k] for k in cls.__dataclass_fields__})
