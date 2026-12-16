from ..postgres_provider import PostgresProvider
class CheckpointRepository:
    def __init__(self, provider=None): self.provider = provider or PostgresProvider()
    def history(self): return self.provider.fetch('SELECT * FROM futures.history_download_batches')
    def metadata(self): return self.provider.fetch('SELECT * FROM futures.metadata_download_batches')
