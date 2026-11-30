-- ============================================================
-- LibraryHub 스키마 정의 (SQLite)
-- 목적 : 도서관 도서/회원/대출/예약/연체료 데이터를 저장하는 5개 테이블 정의
-- 사용처: libraryhub.db.connection.init_schema() 가 앱 시작 시 실행한다.
-- 주의 : 모든 CREATE 문은 IF NOT EXISTS 이므로 여러 번 실행해도 안전하다.
--        날짜는 SQLite 에 DATE 타입이 없으므로 ISO 문자열('YYYY-MM-DD')로 저장한다.
-- ============================================================

-- 1) 도서: 한 권(ISBN)당 한 행. 같은 책이 여러 권이면 total_copies 로 표현한다.
CREATE TABLE IF NOT EXISTS books (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    isbn             TEXT    NOT NULL UNIQUE,                 -- 중복 등록 방지
    title            TEXT    NOT NULL,
    author           TEXT    NOT NULL,
    publisher        TEXT    NOT NULL DEFAULT '',
    category         TEXT    NOT NULL DEFAULT '기타',
    total_copies     INTEGER NOT NULL DEFAULT 1 CHECK (total_copies >= 1),
    available_copies INTEGER NOT NULL DEFAULT 1 CHECK (available_copies >= 0),
    created_at       TEXT    NOT NULL,                        -- 등록일 (YYYY-MM-DD)
    -- 대출 가능 수량이 전체 수량을 넘을 수 없다 (재고 무결성)
    CHECK (available_copies <= total_copies)
);

-- 2) 회원
CREATE TABLE IF NOT EXISTS members (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    phone      TEXT NOT NULL UNIQUE,                          -- 중복 가입 방지용 식별값
    status     TEXT NOT NULL DEFAULT 'ACTIVE'
               CHECK (status IN ('ACTIVE', 'SUSPENDED')),
    joined_at  TEXT NOT NULL                                  -- 가입일 (YYYY-MM-DD)
);

-- 3) 대출: 대출 1건당 1행. returned_at 이 NULL 이면 아직 반납 전이다.
CREATE TABLE IF NOT EXISTS loans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id     INTEGER NOT NULL REFERENCES books(id),
    member_id   INTEGER NOT NULL REFERENCES members(id),
    loaned_at   TEXT    NOT NULL,
    due_date    TEXT    NOT NULL,                             -- 반납 예정일
    returned_at TEXT,                                         -- 실제 반납일 (NULL = 대출 중)
    extend_count INTEGER NOT NULL DEFAULT 0 CHECK (extend_count >= 0),
    status      TEXT    NOT NULL DEFAULT 'ACTIVE'
                CHECK (status IN ('ACTIVE', 'RETURNED'))
);

-- 4) 예약: 재고가 없는 책을 대기열에 올린다.
CREATE TABLE IF NOT EXISTS reservations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id     INTEGER NOT NULL REFERENCES books(id),
    member_id   INTEGER NOT NULL REFERENCES members(id),
    reserved_at TEXT    NOT NULL,
    status      TEXT    NOT NULL DEFAULT 'WAITING'
                CHECK (status IN ('WAITING', 'READY', 'FULFILLED', 'CANCELLED'))
);

-- 5) 연체료: 연체 상태로 반납된 대출 1건당 최대 1행 (loan_id UNIQUE).
CREATE TABLE IF NOT EXISTS fines (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    loan_id      INTEGER NOT NULL UNIQUE REFERENCES loans(id),
    member_id    INTEGER NOT NULL REFERENCES members(id),
    overdue_days INTEGER NOT NULL CHECK (overdue_days > 0),
    amount       INTEGER NOT NULL CHECK (amount > 0),         -- 원 단위
    paid         INTEGER NOT NULL DEFAULT 0 CHECK (paid IN (0, 1)),
    created_at   TEXT    NOT NULL,
    paid_at      TEXT
);

-- 인덱스: 자주 쓰는 조회 조건에 맞춘다.
CREATE INDEX IF NOT EXISTS idx_books_title        ON books(title);
CREATE INDEX IF NOT EXISTS idx_books_author       ON books(author);
CREATE INDEX IF NOT EXISTS idx_loans_member_status ON loans(member_id, status);
CREATE INDEX IF NOT EXISTS idx_loans_book         ON loans(book_id);
CREATE INDEX IF NOT EXISTS idx_resv_book_status   ON reservations(book_id, status);
CREATE INDEX IF NOT EXISTS idx_fines_member_paid  ON fines(member_id, paid);
