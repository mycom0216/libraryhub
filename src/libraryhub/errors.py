"""도메인 예외 정의 모듈.

목적: 업무 규칙 위반을 일반 예외(ValueError 등)와 구분하기 위한 예외 계층.
역할: 서비스 계층이 발생시키고, CLI 가 잡아서 사용자에게 한국어 메시지로 보여준다.
사용처: libraryhub.service.*, libraryhub.cli, tests.
"""


class LibraryError(Exception):
    """모든 LibraryHub 업무 예외의 부모 클래스."""


class ValidationError(LibraryError):
    """입력값이 형식/범위 규칙에 맞지 않을 때 (빈 이름, 잘못된 날짜 등)."""


class NotFoundError(LibraryError):
    """요청한 도서/회원/대출/예약/연체료가 존재하지 않을 때."""


class RuleViolationError(LibraryError):
    """업무 규칙 위반 (대출 한도 초과, 재고 없음, 연장 불가 등)."""
