def test_sql_masking_library(database_url):
    from app.database import engine

    with engine.connect() as connection:
        row = connection.exec_driver_sql(
            """
            SELECT
                sdms.mask_text('4111111111111111', 'CARD', '{}') AS card,
                sdms.mask_text('ivanov@example.test', 'EMAIL', '{}') AS email,
                sdms.mask_text('1985-04-12', 'DATE_YEAR', '{}') AS year,
                sdms.mask_text('95000', 'NUMERIC_NOISE', '{}') AS noise,
                sdms.mask_text('abcdef', 'PARTIAL', '{"keep_start":1,"keep_end":2}') AS partial,
                sdms.mask_text('4111111111111111', 'FULL', '{}') AS full
            """
        ).mappings().one()
    assert row["card"] == "**** **** **** 1111"
    assert row["email"] == "i***@example.test"
    assert row["year"] == "1985-01-01"
    assert row["noise"] not in ("95000", "***")
    assert row["partial"] == "a***ef"
    assert row["full"] == "***"
