# LibraryHub

도서관의 **도서 · 회원 · 대출/반납/연장 · 연체료 · 예약 · 인기 도서 통계**를 관리하는 Python CLI 시스템입니다.
외부 패키지 없이 **Python 3.10+ 표준 라이브러리(sqlite3, argparse, dataclasses, unittest)** 만 사용합니다.

## 주요 기능

- 도서 등록 / 검색(제목·저자·ISBN, 분류, 대출 가능 여부)
- 회원 등록 / 조회 / 이용 정지
- 대출: **회원당 최대 5권**, 재고 확인, 같은 책 중복 대출 금지, 미납 연체료가 있으면 대출 제한
- 반납: 재고 복구, 연체 시 **연체료 자동 계산(일 100원)**
- 연장: 대출 1건당 **1회(+7일)**, 연체 중이거나 다른 회원이 예약 중이면 불가
- 예약: 재고 없는 책 선착순 예약, 반납 시 1순위 예약자에게 한 권을 확보(READY)
- 연체 현황, 연체료 납부, **인기 도서 통계**

## 설치 및 실행

설치할 것이 없습니다. Python 3.10 이상만 있으면 됩니다.

```bash
git clone <저장소 주소>
cd libraryhub

python main.py init                    # DB 생성 (기본 data/libraryhub.db)
python main.py seed                    # 샘플 데이터 입력
python -m libraryhub --help            # 패키지로 실행하려면 PYTHONPATH=src 필요 (Windows PowerShell: $env:PYTHONPATH="src")
```

공통 옵션: `--db <파일>` DB 경로, `--today YYYY-MM-DD` 기준일(연체 시연용, 기본 오늘).

## 명령어 목록

| 명령 | 설명 |
|------|------|
| `init` | DB 스키마 생성 |
| `seed` | 샘플 데이터 입력 |
| `add-book <isbn> <제목> <저자> [--publisher] [--category] [--copies]` | 도서 등록 |
| `search [키워드] [--category] [--available]` | 도서 검색 |
| `add-member <이름> <전화번호>` | 회원 등록 |
| `members` / `member-status <회원id> <ACTIVE\|SUSPENDED>` | 회원 목록 / 상태 변경 |
| `borrow <회원id> <도서id>` | 대출 |
| `return <대출id>` | 반납 |
| `extend <대출id>` | 연장 |
| `loans [--member id] [--all]` | 대출 목록 |
| `reserve <회원id> <도서id>` / `cancel-reservation <예약id>` / `reservations [--member id]` | 예약 |
| `overdue` | 연체 중인 대출과 예상 연체료 |
| `fines [--member id] [--unpaid]` / `pay-fine <연체료id>` | 연체료 조회 / 납부 |
| `popular [--limit N] [--days N]` | 인기 도서 통계 |

## 실행 예시 (실제 출력)

기준일 `2026-11-30` 으로 `seed` 후 실행한 결과입니다. (`python main.py --today 2026-11-30 ...`)

```text
$ python main.py seed
시드 완료: 도서 8종, 회원 5명, 대출 이력 9건

$ python main.py search 파이썬
[7] 이펙티브 파이썬 / 브렛 슬라킨 / IT / 재고 1/1 / ISBN 9788960777330
[2] 파이썬 코딩의 기술 / 브렛 슬라킨 / IT / 재고 3/3 / ISBN 9788954699075

$ python main.py overdue
[8] 회원 3 / 어린 왕자 / 예정 2026-11-24 / 연체 6일 / 예상 연체료 600원

$ python main.py borrow 1 4
오류: 대출 가능한 재고가 없습니다: 어린 왕자 (예약을 이용하세요)

$ python main.py reserve 1 4
예약 완료: 예약번호 1 / 상태 WAITING

$ python main.py reserve 2 4
예약 완료: 예약번호 2 / 상태 WAITING

$ python main.py return 8
반납 완료: 대출번호 8 / 반납일 2026-11-30
연체 6일 -> 연체료 600원 발생 (연체료번호 1)

$ python main.py reservations
[1] 회원 1 / 어린 왕자 / 2026-11-30 / READY
[2] 회원 2 / 어린 왕자 / 2026-11-30 / WAITING

$ python main.py borrow 3 5
오류: 미납 연체료 600원이 있어 대출할 수 없습니다.

$ python main.py borrow 5 4
오류: 대출 가능한 재고가 없습니다: 어린 왕자 (예약을 이용하세요)

$ python main.py pay-fine 1
납부 완료: 연체료번호 1 / 600원

$ python main.py borrow 1 4
대출 완료: 대출번호 11 / 어린 왕자 / 반납예정일 2026-12-14

$ python main.py extend 11
오류: 다른 회원이 예약 중인 도서는 연장할 수 없습니다.

$ python main.py popular --limit 3
1위 파이썬 코딩의 기술 / 브렛 슬라킨 / 대출 4회
2위 채식주의자 / 한강 / 대출 2회
3위 데미안 / 헤르만 헤세 / 대출 1회
```

## 테스트

```bash
python -m unittest discover -s tests
```

30개 테스트가 대출 한도, 재고, 연장, 연체료, 예약 승격, 통계, CLI 종료 코드 등을 검증합니다. (결과는 [포트폴리오](docs/05-포트폴리오.md) 참고)

## 폴더 구조

```text
libraryhub/
├── main.py                     # python main.py <명령> 실행 스크립트
├── README.md  LICENSE  .gitignore
├── data/
│   ├── sample_books.csv        # 시드용 도서 8종
│   └── sample_members.csv      # 시드용 회원 5명
├── src/libraryhub/
│   ├── __main__.py             # python -m libraryhub 진입점
│   ├── cli.py                  # argparse 명령 정의 / 출력
│   ├── models.py               # dataclass 모델 (Book, Member, Loan, Reservation, Fine)
│   ├── policy.py               # 정책 상수(5권, 14일, 100원 ...)와 순수 계산 함수
│   ├── errors.py               # 도메인 예외
│   ├── seed.py                 # 샘플 데이터 입력
│   ├── db/
│   │   ├── schema.sql          # 테이블 5개 + 인덱스 DDL
│   │   └── connection.py       # 연결 / 스키마 자동 생성
│   └── service/
│       ├── book_service.py     # 도서 등록/검색
│       ├── member_service.py   # 회원
│       ├── loan_service.py     # 대출/반납/연장
│       ├── reservation_service.py  # 예약
│       ├── fine_service.py     # 연체료/연체 현황
│       └── stats_service.py    # 인기 도서 통계
├── tests/                      # unittest 30개
└── docs/                       # 설계 문서 5종
```

## 문서

1. [요구사항 분석서](docs/01-요구사항분석서.md)
2. [요구사항 명세서](docs/02-요구사항명세서.md)
3. [데이터 정의서 (ERD 포함)](docs/03-데이터정의서.md)
4. [순서도](docs/04-순서도.md)
5. [포트폴리오](docs/05-포트폴리오.md)

## 라이선스

MIT License - [LICENSE](LICENSE)
