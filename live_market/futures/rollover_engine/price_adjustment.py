from decimal import Decimal

def gap(event):
    return Decimal(str(event['new_open']))-Decimal(str(event['old_close']))
class ResearchAdjustment:
    """Forward additive adjustment, available only after new bar observation."""
    def __init__(self): self.offset=Decimal(0)
    def roll(self,event): self.offset-=gap(event)
    def price(self,raw): return Decimal(str(raw))+self.offset
