"""대출/반납/연장/연체료/예약 테스트.

목적: 핵심 업무 규칙(FR-006~019)을 검증한다.
"""

import unittest
from datetime import timedelta

import _bootstrap
from libraryhub.errors import RuleViolationError
from libraryhub.service import (book_service, fine_service, loan_service,
                                member_service, reservation_service)

BASE = _bootstrap.BASE


class LoanTest(unittest.TestCase):
    """대출/반납/연장 테스트."""

    def setUp(self):
        """새 메모리 DB 준비."""
        self.conn, self.b1, self.b2, self.m1, self.m2 = _bootstrap.make_db()

    def test_borrow_decreases_stock_and_sets_due_date(self):
        """대출하면 재고가 1 줄고 반납예정일은 14일 뒤."""
        loan = loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE)
        self.assertEqual(loan.due_date, (BASE + timedelta(days=14)).isoformat())
        self.assertEqual(book_service.get_book(self.conn, self.b2.id).available_copies, 2)

    def test_borrow_limit_5_books(self):
        """6번째 대출은 거부된다 (회원당 최대 5권)."""
        for i in range(5):
            b = book_service.add_book(self.conn, f"X{i}", f"책{i}", "저자", today=BASE)
            loan_service.borrow(self.conn, self.m1.id, b.id, BASE)
        extra = book_service.add_book(self.conn, "X9", "여섯번째", "저자", today=BASE)
        with self.assertRaises(RuleViolationError):
            loan_service.borrow(self.conn, self.m1.id, extra.id, BASE)

    def test_borrow_out_of_stock(self):
        """재고 0 인 책은 대출할 수 없다."""
        loan_service.borrow(self.conn, self.m1.id, self.b1.id, BASE)
        with self.assertRaises(RuleViolationError):
            loan_service.borrow(self.conn, self.m2.id, self.b1.id, BASE)

    def test_borrow_same_book_twice_rejected(self):
        """같은 회원이 같은 책을 중복 대출할 수 없다."""
        loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE)
        with self.assertRaises(RuleViolationError):
            loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE)

    def test_suspended_member_cannot_borrow(self):
        """정지된 회원은 대출 불가."""
        member_service.set_status(self.conn, self.m1.id, "SUSPENDED")
        with self.assertRaises(RuleViolationError):
            loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE)

    def test_return_on_time_no_fine(self):
        """기한 내 반납은 연체료 없음, 재고 복구."""
        loan = loan_service.borrow(self.conn, self.m1.id, self.b1.id, BASE)
        returned, fine = loan_service.return_book(self.conn, loan.id, BASE + timedelta(days=14))
        self.assertIsNone(fine)
        self.assertEqual(returned.status, "RETURNED")
        self.assertEqual(book_service.get_book(self.conn, self.b1.id).available_copies, 1)

    def test_return_late_creates_fine_100_per_day(self):
        """5일 연체 반납 -> 500원 연체료 생성."""
        loan = loan_service.borrow(self.conn, self.m1.id, self.b1.id, BASE)
        _, fine = loan_service.return_book(self.conn, loan.id, BASE + timedelta(days=19))
        self.assertEqual((fine.overdue_days, fine.amount, fine.paid), (5, 500, 0))

    def test_double_return_rejected(self):
        """이미 반납한 대출을 다시 반납할 수 없다."""
        loan = loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE)
        loan_service.return_book(self.conn, loan.id, BASE)
        with self.assertRaises(RuleViolationError):
            loan_service.return_book(self.conn, loan.id, BASE)

    def test_extend_once_only(self):
        """연장은 1회만, +7일."""
        loan = loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE)
        ext = loan_service.extend(self.conn, loan.id, BASE + timedelta(days=5))
        self.assertEqual(ext.due_date, (BASE + timedelta(days=21)).isoformat())
        self.assertEqual(ext.extend_count, 1)
        with self.assertRaises(RuleViolationError):
            loan_service.extend(self.conn, loan.id, BASE + timedelta(days=6))

    def test_extend_overdue_rejected(self):
        """연체 중에는 연장할 수 없다."""
        loan = loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE)
        with self.assertRaises(RuleViolationError):
            loan_service.extend(self.conn, loan.id, BASE + timedelta(days=20))

    def test_unpaid_fine_blocks_borrow_until_paid(self):
        """미납 연체료가 있으면 대출 불가, 납부하면 다시 가능."""
        loan = loan_service.borrow(self.conn, self.m1.id, self.b1.id, BASE)
        _, fine = loan_service.return_book(self.conn, loan.id, BASE + timedelta(days=16))
        self.assertEqual(fine_service.unpaid_total(self.conn, self.m1.id), 200)
        with self.assertRaises(RuleViolationError):
            loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE + timedelta(days=16))
        fine_service.pay_fine(self.conn, fine.id, BASE + timedelta(days=16))
        loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE + timedelta(days=16))
        with self.assertRaises(RuleViolationError):  # 이미 낸 연체료 재납부 불가
            fine_service.pay_fine(self.conn, fine.id)

    def test_overdue_list(self):
        """기준일에 연체 중인 대출만 예상 연체료와 함께 조회된다."""
        loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE)
        rows = fine_service.list_overdue_loans(self.conn, BASE + timedelta(days=17))
        self.assertEqual([(d, a) for _, d, a in rows], [(3, 300)])
        self.assertEqual(fine_service.list_overdue_loans(self.conn, BASE + timedelta(days=14)), [])


class ReservationTest(unittest.TestCase):
    """예약 테스트."""

    def setUp(self):
        """새 DB 에서 회원1 이 한 권뿐인 책을 빌린 상태로 시작."""
        self.conn, self.b1, self.b2, self.m1, self.m2 = _bootstrap.make_db()
        self.loan = loan_service.borrow(self.conn, self.m1.id, self.b1.id, BASE)

    def test_cannot_reserve_when_in_stock(self):
        """재고가 있으면 예약 불가."""
        with self.assertRaises(RuleViolationError):
            reservation_service.reserve(self.conn, self.m2.id, self.b2.id, BASE)

    def test_reserve_and_duplicate_rejected(self):
        """재고 없는 책은 예약 가능, 중복 예약 불가, 본인이 빌린 책 예약 불가."""
        r = reservation_service.reserve(self.conn, self.m2.id, self.b1.id, BASE)
        self.assertEqual(r.status, "WAITING")
        with self.assertRaises(RuleViolationError):
            reservation_service.reserve(self.conn, self.m2.id, self.b1.id, BASE)
        with self.assertRaises(RuleViolationError):
            reservation_service.reserve(self.conn, self.m1.id, self.b1.id, BASE)

    def test_return_promotes_first_waiting_to_ready_and_holds_copy(self):
        """반납되면 예약자가 READY 가 되고, 제3자는 그 책을 가로챌 수 없다."""
        r = reservation_service.reserve(self.conn, self.m2.id, self.b1.id, BASE)
        loan_service.return_book(self.conn, self.loan.id, BASE + timedelta(days=1))
        self.assertEqual(reservation_service.get_reservation(self.conn, r.id).status, "READY")
        m3 = member_service.add_member(self.conn, "회원3", "010-0000-0003", BASE)
        with self.assertRaises(RuleViolationError):  # 재고 1권이 m2 몫으로 잡혀 있음
            loan_service.borrow(self.conn, m3.id, self.b1.id, BASE + timedelta(days=1))
        # 예약자 본인은 빌릴 수 있고, 예약은 FULFILLED 로 닫힌다.
        loan_service.borrow(self.conn, self.m2.id, self.b1.id, BASE + timedelta(days=1))
        self.assertEqual(reservation_service.get_reservation(self.conn, r.id).status, "FULFILLED")

    def test_cancel_ready_promotes_next(self):
        """READY 예약을 취소하면 다음 대기자가 READY 가 된다."""
        m3 = member_service.add_member(self.conn, "회원3", "010-0000-0003", BASE)
        r2 = reservation_service.reserve(self.conn, self.m2.id, self.b1.id, BASE)
        r3 = reservation_service.reserve(self.conn, m3.id, self.b1.id, BASE + timedelta(days=1))
        loan_service.return_book(self.conn, self.loan.id, BASE + timedelta(days=2))
        reservation_service.cancel(self.conn, r2.id)
        self.assertEqual(reservation_service.get_reservation(self.conn, r2.id).status, "CANCELLED")
        self.assertEqual(reservation_service.get_reservation(self.conn, r3.id).status, "READY")

    def test_extend_blocked_when_others_waiting(self):
        """다른 회원이 예약 중이면 연장할 수 없다."""
        reservation_service.reserve(self.conn, self.m2.id, self.b1.id, BASE)
        with self.assertRaises(RuleViolationError):
            loan_service.extend(self.conn, self.loan.id, BASE + timedelta(days=1))


if __name__ == "__main__":
    unittest.main()
