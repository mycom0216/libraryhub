"""루트 실행 스크립트: ``python main.py <명령>``.

src/ 를 import 경로에 추가한 뒤 libraryhub CLI 를 실행한다.
(패키지를 설치하지 않고도 실행할 수 있게 하기 위함)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from libraryhub.cli import main  # noqa: E402  (경로 추가 이후에 import 해야 한다)

if __name__ == "__main__":
    sys.exit(main())
