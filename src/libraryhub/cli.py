"""명령행 인터페이스(CLI) 모듈.

목적: argparse 로 명령어를 정의하고, 서비스 함수를 호출해 결과를 한국어로 출력한다.
역할: 사용자 입력 파싱 -> 서비스 호출 -> 출력. 업무 규칙은 service 계층에 있고 여기엔 없다.
사용처: ``python -m libraryhub <명령>`` (__main__.py), 루트 main.py.
"""

import argparse
import sys
from datetime import date
from typing import List, Optional

from . import policy, seed as seed_module
from .db.connection import connect
from .errors import LibraryError
from .service import (book_service, fine_service, loan_service, member_service,
                      reservation_service, stats_service)

DEFAULT_DB = "data/libraryhub.db"


def build_parser() -> argparse.ArgumentParser:
    """모든 명령어를 등록한 ArgumentParser 를 만든다.

    인자: 없음. 반환값: 설정이 끝난 ArgumentParser.
    """
    p = argparse.ArgumentParser(prog="libraryhub", description="도서관 관리 시스템 LibraryHub")
    p.add_argument("--db", default=DEFAULT_DB, help=f"DB 파일 경로 (기본 {DEFAULT_DB})")
    p.add_argument("--today", help="기준일 YYYY-MM-DD (연체 시연/테스트용, 기본 오늘)")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="DB 스키마 생성")
    sub.add_parser("seed", help="샘플 데이터 입력")

    a = sub.add_parser("add-book", help="도서 등록")
    a.add_argument("isbn"); a.add_argument("title"); a.add_argument("author")
    a.add_argument("--publisher", default=""); a.add_argument("--category", default="기타")
    a.add_argument("--copies", type=int, default=1)

    a = sub.add_parser("search", help="도서 검색(키워드 없으면 전체)")
    a.add_argument("keyword", nargs="?", default="")
    a.add_argument("--category"); a.add_argument("--available", action="store_true",
                                                 help="대출 가능한 책만")

    a = sub.add_parser("add-member", help="회원 등록")
    a.add_argument("name"); a.add_argument("phone")

    sub.add_parser("members", help="회원 목록")
    a = sub.add_parser("member-status", help="회원 상태 변경")
    a.add_argument("member_id", type=int); a.add_argument("status", choices=member_service.VALID_STATUS)

    a = sub.add_parser("borrow", help="대출")
    a.add_argument("member_id", type=int); a.add_argument("book_id", type=int)
    a = sub.add_parser("return", help="반납")
    a.add_argument("loan_id", type=int)
    a = sub.add_parser("extend", help="대출 연장(1회)")
    a.add_argument("loan_id", type=int)
    a = sub.add_parser("loans", help="대출 목록")
    a.add_argument("--member", type=int); a.add_argument("--all", action="store_true",
                                                         help="반납 완료 포함")

    a = sub.add_parser("reserve", help="예약")
    a.add_argument("member_id", type=int); a.add_argument("book_id", type=int)
    a = sub.add_parser("cancel-reservation", help="예약 취소")
    a.add_argument("reservation_id", type=int)
    a = sub.add_parser("reservations", help="예약 목록")
    a.add_argument("--member", type=int)

    sub.add_parser("overdue", help="연체 중인 대출 목록")
    a = sub.add_parser("fines", help="연체료 목록")
    a.add_argument("--member", type=int); a.add_argument("--unpaid", action="store_true")
    a = sub.add_parser("pay-fine", help="연체료 납부")
    a.add_argument("fine_id", type=int)

    a = sub.add_parser("popular", help="인기 도서 통계")
    a.add_argument("--limit", type=int, default=5)
    a.add_argument("--days", type=int, help="최근 N일만 집계")
    return p


def _print_books(books) -> None:
    """도서 리스트를 한 줄씩 출력한다. 인자: books. 반환값: 없음."""
    if not books:
        print("검색 결과가 없습니다.")
    for b in books:
        print(f"[{b.id}] {b.title} / {b.author} / {b.category} "
              f"/ 재고 {b.available_copies}/{b.total_copies} / ISBN {b.isbn}")


def run(args: argparse.Namespace) -> None:
    """파싱된 인자에 따라 명령을 실행한다.

    인자: args - build_parser().parse_args() 결과.
    반환값: 없음 (결과는 표준출력).
    예외: LibraryError - 업무 규칙 위반 (main() 이 잡아서 처리).
    """
    # 이 호출에서 사용할 날짜를 한 번 결정해 서비스에 넘긴다. 명령 하나에서 서로 다른 시각을 조회하는 대신 같은 기준일을 유지한다.
    today = policy.parse_date(args.today) if args.today else date.today()
    conn = connect(args.db)
    try:
        c = args.command
        if c == "init":
            print(f"DB 준비 완료: {args.db}")
        elif c == "seed":
            print(seed_module.seed(conn, today))
        elif c == "add-book":
            b = book_service.add_book(conn, args.isbn, args.title, args.author,
                                      args.publisher, args.category, args.copies, today)
            print(f"도서 등록 완료: [{b.id}] {b.title} ({b.total_copies}권)")
        elif c == "search":
            _print_books(book_service.search_books(conn, args.keyword, args.category,
                                                   args.available))
        elif c == "add-member":
            m = member_service.add_member(conn, args.name, args.phone, today)
            print(f"회원 등록 완료: [{m.id}] {m.name}")
        elif c == "members":
            for m in member_service.list_members(conn):
                owed = fine_service.unpaid_total(conn, m.id)
                print(f"[{m.id}] {m.name} / {m.phone} / {m.status} / 대출 "
                      f"{loan_service.count_active_loans(conn, m.id)}권 / 미납 {owed}원")
        elif c == "member-status":
            m = member_service.set_status(conn, args.member_id, args.status)
            print(f"회원 상태 변경: {m.name} -> {m.status}")
        elif c == "borrow":
            loan = loan_service.borrow(conn, args.member_id, args.book_id, today)
            book = book_service.get_book(conn, loan.book_id)
            print(f"대출 완료: 대출번호 {loan.id} / {book.title} / 반납예정일 {loan.due_date}")
        elif c == "return":
            loan, fine = loan_service.return_book(conn, args.loan_id, today)
            print(f"반납 완료: 대출번호 {loan.id} / 반납일 {loan.returned_at}")
            if fine:
                print(f"연체 {fine.overdue_days}일 -> 연체료 {fine.amount}원 발생 (연체료번호 {fine.id})")
        elif c == "extend":
            loan = loan_service.extend(conn, args.loan_id, today)
            print(f"연장 완료: 대출번호 {loan.id} / 새 반납예정일 {loan.due_date}")
        elif c == "loans":
            loans = loan_service.list_loans(conn, args.member, not args.all)
            if not loans:
                print("대출 내역이 없습니다.")
            for l in loans:
                title = book_service.get_book(conn, l.book_id).title
                print(f"[{l.id}] 회원 {l.member_id} / {title} / 대출 {l.loaned_at} / "
                      f"예정 {l.due_date} / {l.status} / 연장 {l.extend_count}회")
        elif c == "reserve":
            r = reservation_service.reserve(conn, args.member_id, args.book_id, today)
            print(f"예약 완료: 예약번호 {r.id} / 상태 {r.status}")
        elif c == "cancel-reservation":
            r = reservation_service.cancel(conn, args.reservation_id)
            print(f"예약 취소: 예약번호 {r.id} / 상태 {r.status}")
        elif c == "reservations":
            rows = reservation_service.list_reservations(conn, args.member)
            if not rows:
                print("진행 중인 예약이 없습니다.")
            for r in rows:
                title = book_service.get_book(conn, r.book_id).title
                print(f"[{r.id}] 회원 {r.member_id} / {title} / {r.reserved_at} / {r.status}")
        elif c == "overdue":
            rows = fine_service.list_overdue_loans(conn, today)
            if not rows:
                print("연체 중인 대출이 없습니다.")
            for l, days, amount in rows:
                title = book_service.get_book(conn, l.book_id).title
                print(f"[{l.id}] 회원 {l.member_id} / {title} / 예정 {l.due_date} / "
                      f"연체 {days}일 / 예상 연체료 {amount}원")
        elif c == "fines":
            rows = fine_service.list_fines(conn, args.member, args.unpaid)
            if not rows:
                print("연체료 내역이 없습니다.")
            for f in rows:
                print(f"[{f.id}] 회원 {f.member_id} / 대출 {f.loan_id} / {f.overdue_days}일 / "
                      f"{f.amount}원 / {'납부' if f.paid else '미납'}")
        elif c == "pay-fine":
            f = fine_service.pay_fine(conn, args.fine_id, today)
            print(f"납부 완료: 연체료번호 {f.id} / {f.amount}원")
        elif c == "popular":
            rows = stats_service.popular_books(conn, args.limit, args.days, today)
            if not rows:
                print("대출 이력이 없습니다.")
            for rank, (b, cnt) in enumerate(rows, 1):
                print(f"{rank}위 {b.title} / {b.author} / 대출 {cnt}회")
    finally:
        conn.close()


def main(argv: Optional[List[str]] = None) -> int:
    """프로그램 진입점.

    인자: argv - 명령행 인자 리스트(None 이면 sys.argv 사용).
    반환값: 종료 코드 (0 성공, 1 업무 오류).
    """
    # Windows 콘솔 인코딩이 cp949 여도 한글이 깨지지 않도록 UTF-8 로 맞춘다.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        run(args)
    except LibraryError as e:
        # 업무 규칙 위반은 트레이스백 대신 읽기 쉬운 메시지로 보여 준다.
        print(f"오류: {e}", file=sys.stderr)
        return 1
    return 0
