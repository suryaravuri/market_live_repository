from ..postgres_provider import PostgresProvider
class MetadataRepository:
    def __init__(self, provider=None): self.provider = provider or PostgresProvider()
    def definitions(self, publisher_id, instrument_id):
        return self.provider.fetch('SELECT * FROM futures.contract_definitions WHERE publisher_id=%s AND instrument_id=%s ORDER BY ts_recv',(publisher_id,instrument_id))
    def statistics(self, publisher_id, instrument_id):
        return self.provider.fetch('SELECT * FROM futures.statistics_events WHERE publisher_id=%s AND instrument_id=%s ORDER BY ts_recv',(publisher_id,instrument_id))
