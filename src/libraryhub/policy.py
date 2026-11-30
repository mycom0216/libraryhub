"""도서관 운영 정책(상수)과 순수 계산 함수 모듈.

목적: 대출 한도, 대출 기간, 연체료 단가 같은 "정책 값"과 날짜/요금 계산을 한곳에 모은다.
역할: DB 에 의존하지 않는 순수 함수만 둔다 -> 테스트하기 쉽고, 정책 변경 시 이 파일만 고친다.
사용처: libraryhub.service.loan_service, fine_service, cli.
"""

from datetime import date, timedelta

from .errors import ValidationError

MAX_ACTIVE_LOANS = 5      # 회원 1명이 동시에 빌릴 수 있는 최대 권수
LOAN_PERIOD_DAYS = 14     # 기본 대출 기간(일)
EXTEND_DAYS = 7           # 연장 1회당 늘어나는 기간(일)
MAX_EXTENSIONS = 1        # 대출 1건당 연장 가능 횟수
FINE_PER_DAY = 100        # 연체 1일당 연체료(원)


def parse_date(text: str) -> date:
    """'YYYY-MM-DD' 문자열을 date 로 변환한다.

    인자: text - ISO 형식 날짜 문자열.
    반환값: date 객체.
    예외: ValidationError - 형식이 잘못되었을 때.
    """
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ValidationError(f"날짜 형식이 올바르지 않습니다(YYYY-MM-DD): {text!r}")


def calc_due_date(loaned_on: date) -> date:
    """대출일로부터 반납 예정일을 계산한다.

    인자: loaned_on - 대출일.
    반환값: 대출일 + LOAN_PERIOD_DAYS.
    """
    return loaned_on + timedelta(days=LOAN_PERIOD_DAYS)


def calc_overdue_days(due: date, returned: date) -> int:
    """연체 일수를 계산한다.

    인자: due - 반납 예정일, returned - 실제 반납일(또는 기준일).
    반환값: 연체 일수. 기한 당일까지는 연체가 아니므로 0, 하루라도 넘으면 1부터 시작.
    """
    # max(0, ...) : 기한 전에 반납하면 음수가 나오므로 0 으로 막는다.
    return max(0, (returned - due).days)


def calc_fine(overdue_days: int) -> int:
    """연체 일수로 연체료(원)를 계산한다.

    인자: overdue_days - 연체 일수(0 이상).
    반환값: overdue_days * FINE_PER_DAY.
    예외: ValidationError - 음수가 들어왔을 때.
    """
    if overdue_days < 0:
        raise ValidationError("연체 일수는 음수일 수 없습니다.")
    return overdue_days * FINE_PER_DAY
