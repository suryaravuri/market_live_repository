from .transaction_manager import transaction
class PostgresProvider:
    def fetch(self, query, params=()):
        with transaction() as conn:
            return conn.execute(query, params).fetchall()
