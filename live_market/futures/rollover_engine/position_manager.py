class PositionManager:
    """Safety state only; never creates fills or computes P&L."""
    def __init__(self): self.position=None; self.unresolved=False
    def open(self,identity):
        if self.position is not None or self.unresolved: raise ValueError('Position blocked')
        self.position=tuple(identity)
    def observe(self,identity):
        if self.position is not None and self.position!=tuple(identity): self.unresolved=True
        return 'UNRESOLVED_EXIT' if self.unresolved else 'NO_SYNTHETIC_FILL'
