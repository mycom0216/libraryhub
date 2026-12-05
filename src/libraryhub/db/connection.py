"""DB 연결 및 스키마 초기화 모듈.

목적: SQLite 연결을 만들고, 앱 시작 시 schema.sql 을 실행해 테이블을 자동 생성한다.
역할: 모든 서비스/CLI 가 이 모듈의 ``connect()`` 로 연결을 얻는다.
사용처: libraryhub.cli, tests.
"""

import sqlite3
from pathlib import Path

# schema.sql 은 이 파일과 같은 폴더에 있다.
SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def init_schema(conn: sqlite3.Connection) -> None:
    """schema.sql 을 읽어 모든 테이블/인덱스를 생성한다.

    인자:
        conn: 열려 있는 SQLite 연결.
    반환값: 없음.
    예외: FileNotFoundError - schema.sql 이 없을 때.
    """
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    # executescript 는 세미콜론으로 구분된 여러 문장을 한 번에 실행한다.
    conn.executescript(sql)


def connect(db_path: str = ":memory:") -> sqlite3.Connection:
    """SQLite 연결을 열고 스키마를 보장한다.

    인자:
        db_path: DB 파일 경로. ':memory:' 면 메모리 DB(테스트용).
    반환값:
        row_factory 가 sqlite3.Row 로 설정된 연결 (컬럼명으로 접근 가능).
    예외: sqlite3.Error - 파일을 열 수 없을 때.
    """
    if db_path != ":memory:":
        # data/ 폴더가 없어도 첫 실행이 되도록 부모 폴더를 만들어 준다.
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    # SQLite 는 기본적으로 외래키 검사를 끄고 있으므로 명시적으로 켠다.
    # 외래 키 설정은 데이터베이스 파일의 전역 속성이 아니라 열린 연결마다 적용되는 옵션이다. 새 연결을 만들 때마다 켠다.
    conn.execute("PRAGMA foreign_keys = ON")
    init_schema(conn)
    return conn
