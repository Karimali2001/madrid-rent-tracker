"""Listing, LongTermRental and SeasonalRental classes."""

from __future__ import annotations

from madrid_rent_tracker.validators import normalize_district

BILLS_PER_M2 = 2  # our estimate: euros per m² each month

class Listing:
    """ One apartment listing, 
    with everything both kinds of rental share.
    """
    
    kind = "listing"
    
    def __init__(self, data: dict) -> None:
        self.id = data.get("id")
        self.source = data["source"]
        self.url = data["url"]
        self.date_seen = data["date_seen"]
        self.status = data["status"]
        self.price = data["price"]
        self.location = data["location"]
        self.layout = data["layout"]
        self.features = data["features"]
        
    
    def price_per_m2(self) -> float:
        """
        Monthly price divided by the size of the flat.
        """
        
        return round(self.price/self.layout["size_m2"], 1)
    
    def to_dict(self) -> dict:
        """
        Turn the object back into a dictionary, ready for the JSON file.
        """
        
        return {
            "id": self.id,
            "kind": self.kind,
            "source": self.source,
            "url": self.url,
            "date_seen": self.date_seen,
            "status": self.status,
            "price": self.price,
            "location": self.location,
            "layout": self.layout,
            "features": self.features,
        }
        
    def __str__(self) -> str:
        return (
            f"#{self.id} {self.kind} in {self.location['barrio']} "
            f"({self.location['district']}): €{self.price}, "
            f"{self.layout['size_m2']} m², €{self.price_per_m2()}/m²"
        )
        
        
    @classmethod
    def from_dict(cls, data: dict) -> Listing:
        """Create the right kind of listing from a clean dictionary."""
        if data["kind"] == "seasonal":
            return SeasonalRental(data)
        if data["kind"] == "long-term":
            return LongTermRental(data)
        raise ValueError(f"Unknown rental kind: {data['kind']}")
    
    
    @staticmethod
    def is_valid_district(name: str) -> bool:
        """True if the name is one of Madrid's 21 districts."""
        try:
            normalize_district(name)
        except ValueError:
            return False
        return True
    
    
    def matches(self, filters: dict) -> bool:
        """True if the listing passes every filter that was given."""
        if filters.get("kind") and self.kind != filters["kind"]:
            return False
        if filters.get("status") and self.status != filters["status"]:
            return False
        if filters.get("district") and self.location["district"] != filters["district"]:
            return False
        if filters.get("barrio") and self.location["barrio"] != filters["barrio"]:
            return False
        if filters.get("type") and self.layout["property_type"] != filters["type"]:
            return False
        if filters.get("min_price") and self.price < filters["min_price"]:
            return False
        if filters.get("max_price") and self.price > filters["max_price"]:
            return False
        if filters.get("min_m2") and self.layout["size_m2"] < filters["min_m2"]:
            return False
        if filters.get("rooms") and self.layout["rooms"] < filters["rooms"]:
            return False
        if filters.get("baths") and self.layout["bathrooms"] < filters["baths"]:
            return False

        for name in filters.get("features") or []:
            if not self.features.get(name):
                return False

        return True
        
    def estimated_bills(self) -> int:
        """ 
        Estimate the monthly bills from the size of the flat.
        """
        
        return round(self.layout["size_m2"] * BILLS_PER_M2)
    
    
    def comparable_cost(self) -> int:
        """
        Real monthly cost: rent plus estimated bills.
        """
        
        return self.price+self.estimated_bills()
    
    def describe(self) -> str:
        """One line for the user, with the real monthly cost."""
        return f"{self} | real cost €{self.comparable_cost()}/month"
    
    
class LongTermRental(Listing):
    """A normal rental: bills are never included."""

    kind = "long-term"

    def describe(self) -> str:
        return super().describe() + " (bills estimated)"
    

class SeasonalRental(Listing):
    """
    A rental for a few months, sometimes with bills included.
    """
    
    kind = "seasonal"
    
    def __init__(self, data: dict) -> None:
        super().__init__(data)
        self.bills_included = data.get("bills_included")
        self.min_months = data.get("min_months")
        
    def comparable_cost(self) -> int:
        """
        Only the rent if bills are included, otherwise rent plus bills.
        """
        
        if self.bills_included:
            return self.price
        
        return super().comparable_cost()
    

    def describe(self) -> str:
        text = super().describe()
        text += " (bills included)" if self.bills_included else " (bills estimated)"
        
        if self.min_months is not None:
            text += f", minimum stay: {self.min_months} month (s)"
        return text 
    
    def to_dict(self) -> dict:
        data = super().to_dict()
        
        data["bills_included"] = self.bills_included
        data["min_months"] = self.min_months
        
        return data
    
    
    
    