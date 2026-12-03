"""Files that are not tables are refused with a reason; usable ones say what they can do."""

import gzip
import io

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    monkeypatch.setattr(get_settings(), "min_rows", 10)


def upload(content: bytes, filename: str = "data.csv"):
    return client.post("/api/sessions", files={"file": (filename, io.BytesIO(content), "x")})


def sales(rows: int = 40) -> str:
    lines = [f"2024-{1 + i % 12:02d}-{1 + i % 27:02d},{('North', 'South')[i % 2]},{100 + i}"
             for i in range(rows)]  # fmt: skip
    return "date,region,sales\n" + "\n".join(lines) + "\n"


def xlsx(sheets: dict[str, list[list]]) -> bytes:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def error(response) -> tuple[int, str, str]:
    body = response.json()["error"]
    return response.status_code, body["code"], body["message"]


@pytest.mark.parametrize(
    ("content", "says"),
    [
        (b"%PDF-1.7\n...", "PDF"),
        (b"\x89PNG\r\n\x1a\n....", "picture"),
        (b"<!DOCTYPE html><html><body><table></table>", "web page"),
        (b'{"rows": [1, 2, 3]}', "JSON"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1....", "old Excel"),
        (b"abc\x00\x01\x02def", "not a text file"),
    ],
)
def test_files_that_are_not_tables(content, says):
    status, code, message = error(upload(content))
    assert status == 415 and code == "WRONG_FILE_TYPE" and says in message
    assert "column names in the first row" in message  # what a good file looks like


def test_an_excel_file_renamed_to_csv():
    renamed = xlsx({"Sheet1": [["a", "b"], [1, 2]]})
    status, code, message = error(upload(renamed, "report.csv"))
    assert code == "WRONG_FILE_TYPE" and "Excel file with a .csv name" in message


def test_tables_with_nothing_to_analyse():
    people = "name,email\n" + "\n".join(f"Person {i},p{i}@mail.com" for i in range(30))
    status, code, message = error(upload(people.encode()))
    assert (status, code) == (422, "NOT_ANALYSABLE") and "IDs or codes" in message

    status, code, message = error(upload(sales(5).encode()))
    assert code == "NOT_ANALYSABLE" and "only 5 rows" in message

    empty = "a,b,c,d,e,f\n1,2,3,4,5,6\n" + "\n".join(f"{i},,,,," for i in range(29))
    status, code, message = error(upload(empty.encode()))
    assert code == "NOT_ANALYSABLE" and "Most of this file is empty" in message

    text = "notes\n" + "\n".join(f"Called the shop on day {i}, all fine" for i in range(30))
    status, code, message = error(upload(text.encode()))
    assert code == "TOO_FEW_COLUMNS" and "not a table" in message


def test_refused_files_leave_nothing_behind(tmp_path):
    upload(b"name,email\n" + b"\n".join(b"P%d,p%d@x.com" % (i, i) for i in range(30)))
    assert not any(tmp_path.iterdir())


def test_ready_for_and_warnings():
    response = upload(sales(40).encode())
    assert response.status_code == 201, response.text
    readiness = response.json()["readiness"]
    ready = {r["name"]: r["ready"] for r in readiness["ready_for"]}
    assert ready["Totals and averages"] and ready["Comparing groups"]
    assert ready["Trends and unusual days"]
    assert any("Only 40 rows" in w for w in readiness["warnings"])
    session_id = response.json()["session_id"]
    assert client.get(f"/api/sessions/{session_id}").json()["readiness"] == readiness

    no_dates = "region,product,sales\n" + "\n".join(f"R{i % 3},P{i % 5},{i}" for i in range(40))
    readiness = upload(no_dates.encode()).json()["readiness"]
    trends = next(r for r in readiness["ready_for"] if r["name"].startswith("Trends"))
    assert trends["ready"] is False and "no date column" in trends["why"]


def test_totals_pivots_and_personal_columns():
    with_total = sales(30) + ",Grand Total,99999\n"
    response = upload(with_total.encode())
    assert response.json()["rows"] == 30
    assert any("total row" in w for w in response.json()["readiness"]["warnings"])

    pivot = "region,Jan,Feb,Mar,Apr\n" + "\n".join(f"R{i},{i},{i + 1},{i + 2},{i + 3}"
                                                   for i in range(15))  # fmt: skip
    warnings = upload(pivot.encode()).json()["readiness"]["warnings"]
    assert any("summary table" in w for w in warnings)

    people = "date,department,email,salary\n" + "\n".join(
        f"2024-01-{1 + i % 28:02d},D{i % 3},p{i}@x.com,{1000 + i}" for i in range(30)
    )
    warnings = upload(people.encode()).json()["readiness"]["warnings"]
    assert any("look personal (email)" in w for w in warnings)


def test_excel_and_gzip_uploads():
    rows = [["date", "region", "sales"]] + [
        [f"2024-01-{1 + i % 28:02d}", ("North", "South")[i % 2], 100 + i] for i in range(30)
    ]
    book = xlsx({"Notes": [["read me"]], "Sales": rows})
    response = upload(book, "sales.xlsx")
    assert response.status_code == 201, response.text
    assert response.json()["sheet"] == "Sales" and response.json()["rows"] == 30

    packed = gzip.compress(sales(40).encode())
    response = upload(packed, "sales.csv.gz")
    assert response.status_code == 201 and response.json()["rows"] == 40
    assert response.json()["filename"] == "sales.csv"


def test_unpacked_size_and_cells_are_limited(monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    bomb = gzip.compress(b"a,b\n" + b"1,2\n" * 600_000)  # 2.4 MB unpacked, tiny packed
    status, code, message = error(upload(bomb, "big.csv.gz"))
    assert (status, code) == (413, "FILE_TOO_LARGE") and "Unpacked" in message

    monkeypatch.setattr(get_settings(), "max_cells", 60)
    status, code, message = error(upload(sales(40).encode()))
    assert code == "TOO_MANY_CELLS" and "40 rows × 3 columns" in message


def test_health_reports_the_limits(monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 40)
    health = client.get("/api/health").json()
    assert health["max_upload_mb"] == 40 and ".xlsx" in health["accepted"]
