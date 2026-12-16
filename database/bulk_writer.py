from psycopg import sql
def copy_rows(conn, schema, table, columns, rows):
    """Caller owns transaction; no implicit commit or deduplication."""
    count = 0
    with conn.cursor() as cur:
        with cur.copy(sql.SQL('COPY {} ({}) FROM STDIN').format(sql.Identifier(schema, table) if schema else sql.Identifier(table), sql.SQL(',').join(map(sql.Identifier, columns)))) as cp:
            for row in rows:
                cp.write_row(row); count += 1
    return count
