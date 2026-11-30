"""인기 도서 통계, 시드, CLI 통합 테스트.

목적: FR-020(통계), FR-022(시드), CLI 종료 코드/출력을 검증한다.
"""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import timedelta

import _bootstrap
from libraryhub import cli, seed
from libraryhub.db.connection import connect
from libraryhub.errors import ValidationError
from libraryhub.service import loan_service, stats_service

BASE = _bootstrap.BASE


class StatsTest(unittest.TestCase):
    """인기 도서 통계 테스트."""

    def setUp(self):
        """새 DB 준비."""
        self.conn, self.b1, self.b2, self.m1, self.m2 = _bootstrap.make_db()

    def test_popular_order_and_empty(self):
        """대출 횟수 내림차순, 이력 없으면 빈 리스트."""
        self.assertEqual(stats_service.popular_books(self.conn), [])
        for d in (0, 1):  # b2 를 2회, b1 을 1회 대출
            ln = loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE + timedelta(days=d))
            loan_service.return_book(self.conn, ln.id, BASE + timedelta(days=d))
        ln = loan_service.borrow(self.conn, self.m2.id, self.b1.id, BASE)
        loan_service.return_book(self.conn, ln.id, BASE)
        rows = stats_service.popular_books(self.conn, limit=5)
        self.assertEqual([(b.isbn, n) for b, n in rows], [("222", 2), ("111", 1)])
        self.assertEqual(len(stats_service.popular_books(self.conn, limit=1)), 1)

    def test_popular_since_days_filter_and_validation(self):
        """최근 N일 필터와 잘못된 인자 검증."""
        ln = loan_service.borrow(self.conn, self.m1.id, self.b2.id, BASE)
        loan_service.return_book(self.conn, ln.id, BASE)
        today = BASE + timedelta(days=100)
        self.assertEqual(stats_service.popular_books(self.conn, 5, 30, today), [])
        self.assertEqual(len(stats_service.popular_books(self.conn, 5, 200, today)), 1)
        with self.assertRaises(ValidationError):
            stats_service.popular_books(self.conn, limit=0)


class SeedCliTest(unittest.TestCase):
    """시드와 CLI 통합 테스트."""

    def test_seed_is_idempotent(self):
        """시드는 두 번 실행해도 중복 입력하지 않는다."""
        conn = connect(":memory:")
        seed.seed(conn, BASE + timedelta(days=100))
        n = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
        self.assertEqual(n, 8)
        self.assertIn("건너뜁니다", seed.seed(conn))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM books").fetchone()[0], 8)

    def test_cli_borrow_flow_and_error_exit_code(self):
        """CLI 로 시드 -> 대출 성공(0), 규칙 위반은 종료코드 1."""
        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "t.db")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(cli.main(["--db", db, "--today", "2026-06-01", "seed"]), 0)
                self.assertEqual(cli.main(["--db", db, "--today", "2026-06-01",
                                           "borrow", "5", "5"]), 0)
                # 도서 5(사피엔스) 같은 회원 중복 대출 -> 오류
                self.assertEqual(cli.main(["--db", db, "--today", "2026-06-01",
                                           "borrow", "5", "5"]), 1)
            self.assertIn("대출 완료", out.getvalue())
            self.assertIn("이미 대출 중", err.getvalue())


if __name__ == "__main__":
    unittest.main()
