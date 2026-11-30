"""도서/회원/정책 계산 테스트.

목적: 도서 등록·검색(FR-001,002), 회원 등록·상태(FR-003~005), 연체료 계산 함수(FR-013)를 검증한다.
"""

import unittest

import _bootstrap
from libraryhub import policy
from libraryhub.errors import NotFoundError, RuleViolationError, ValidationError
from libraryhub.service import book_service, member_service


class CatalogTest(unittest.TestCase):
    """도서/회원 서비스 테스트."""

    def setUp(self):
        """매 테스트마다 새 메모리 DB 를 만든다."""
        self.conn, self.b1, self.b2, self.m1, self.m2 = _bootstrap.make_db()

    def test_add_book_sets_available_equal_total(self):
        """등록 직후 대출 가능 수량은 보유 수량과 같다."""
        self.assertEqual(self.b2.total_copies, 3)
        self.assertEqual(self.b2.available_copies, 3)

    def test_add_book_duplicate_isbn_rejected(self):
        """같은 ISBN 을 두 번 등록할 수 없다."""
        with self.assertRaises(RuleViolationError):
            book_service.add_book(self.conn, "111", "다른 제목", "저자")

    def test_add_book_validation(self):
        """필수값 누락/권수 0 이하는 ValidationError."""
        with self.assertRaises(ValidationError):
            book_service.add_book(self.conn, "", "제목", "저자")
        with self.assertRaises(ValidationError):
            book_service.add_book(self.conn, "999", "제목", "저자", copies=0)

    def test_search_by_keyword_and_available(self):
        """제목 부분 일치 검색과 대출 가능 필터."""
        self.assertEqual([b.isbn for b in book_service.search_books(self.conn, "여러")], ["222"])
        self.assertEqual(len(book_service.search_books(self.conn)), 2)
        from libraryhub.service import loan_service
        loan_service.borrow(self.conn, self.m1.id, self.b1.id, _bootstrap.BASE)
        avail = book_service.search_books(self.conn, only_available=True)
        self.assertEqual([b.isbn for b in avail], ["222"])  # 재고 0 이 된 책은 제외

    def test_member_duplicate_phone_rejected(self):
        """같은 전화번호로 두 번 가입할 수 없다."""
        with self.assertRaises(RuleViolationError):
            member_service.add_member(self.conn, "다른사람", "010-0000-0001")

    def test_member_status_and_not_found(self):
        """상태 변경, 잘못된 상태값, 없는 회원."""
        m = member_service.set_status(self.conn, self.m1.id, "SUSPENDED")
        self.assertEqual(m.status, "SUSPENDED")
        with self.assertRaises(ValidationError):
            member_service.set_status(self.conn, self.m1.id, "XXX")
        with self.assertRaises(NotFoundError):
            member_service.get_member(self.conn, 9999)


class PolicyTest(unittest.TestCase):
    """policy 순수 함수 테스트."""

    def test_fine_is_100_won_per_day(self):
        """연체료는 일 100원."""
        self.assertEqual(policy.calc_fine(0), 0)
        self.assertEqual(policy.calc_fine(3), 300)
        with self.assertRaises(ValidationError):
            policy.calc_fine(-1)

    def test_overdue_days_boundary(self):
        """기한 당일은 연체 0일, 다음 날부터 1일."""
        from datetime import date
        due = date(2026, 1, 15)
        self.assertEqual(policy.calc_overdue_days(due, date(2026, 1, 10)), 0)
        self.assertEqual(policy.calc_overdue_days(due, date(2026, 1, 15)), 0)
        self.assertEqual(policy.calc_overdue_days(due, date(2026, 1, 16)), 1)

    def test_parse_date_invalid(self):
        """잘못된 날짜 문자열은 ValidationError."""
        with self.assertRaises(ValidationError):
            policy.parse_date("2026/01/01")


if __name__ == "__main__":
    unittest.main()
