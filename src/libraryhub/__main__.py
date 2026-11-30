"""``python -m libraryhub`` 실행 진입점. cli.main() 을 호출하고 종료 코드를 반환한다."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
