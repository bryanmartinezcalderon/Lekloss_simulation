from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional, List
from enum import Enum


@dataclass
class SubscriptionParams:
    rental_period_days: int
    max_rentals_per_period: int
    option_to_choose_rental: bool
    quality_of_rental_product: str
    price: float


class Subscription_Service(Enum):
    """Four subscription options. Each member holds a mutable `params` object so
    simulation code can tweak parameters at runtime.
    """

    # Two subscription options tailored for simulation:
    # - NO_SUBSCRIPTION: behaves like a non-recurring single-rental option
    # - BASIC: monthly recurring subscription with one rental per period
    NO_SUBSCRIPTION = (0, 1, True, "high", 400.0)
    BASIC = (30, 1, False, "basic", 150.0)
    MEDIUM = (30, 2, False, "medium", 200.0)
    PREMIUM = (30, 20, True, "high", 400.0)

    def __init__(self, rental_period_days: int, max_rentals_per_period: int, option_to_choose_rental: bool, quality_of_rental_product: str, price: float):
        # store parameters in a mutable dataclass instance
        self.params = SubscriptionParams(
            rental_period_days=rental_period_days,
            max_rentals_per_period=max_rentals_per_period,
            option_to_choose_rental=option_to_choose_rental,
            quality_of_rental_product=quality_of_rental_product,
            price=price,
        )


@dataclass
class Customer:
    """Represents a customer who can rent objects."""
    id: str
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    rentals: List['Rental_Object'] = field(default_factory=list)
    # subscription-related fields
    subscription: Optional['Subscription_Service'] = None
    subscription_start: Optional[date] = None
    rentals_this_period: int = 0

    def rent(self, item: 'Rental_Object', days: int) -> float:
        """Rent an item for a number of days. Returns the rental cost charged up front."""
        # enforce subscription limits if present
        if self.subscription:
            self._refresh_subscription_period()
            if self.rentals_this_period >= self.subscription.params.max_rentals_per_period:
                raise ValueError("Subscription rental limit reached for this period")
        cost = item.rent_to(self, days)
        self.rentals.append(item)
        if self.subscription:
            self.rentals_this_period += 1
        return cost

    def return_item(self, item: 'Rental_Object') -> float:
        """Return a previously rented item. Returns any late fees due."""
        if item not in self.rentals:
            raise ValueError("Item not rented by this customer")
        fee = item.return_item()
        self.rentals.remove(item)
        return fee

    def start_subscription(self, service: 'Subscription_Service', start_date: Optional[date] = None) -> None:
        """Assign a subscription to the customer and reset period counters."""
        self.subscription = service
        self.subscription_start = start_date or date.today()
        self.rentals_this_period = 0

    def _refresh_subscription_period(self) -> None:
        """Reset the period counters when the subscription period elapses."""
        if not self.subscription or not self.subscription_start:
            return
        period_days = self.subscription.params.rental_period_days
        if date.today() >= (self.subscription_start + timedelta(days=period_days)):
            self.subscription_start = date.today()
            self.rentals_this_period = 0

    def allocate_subscription_item(self, item: 'Rental_Object', days: int) -> float:
        """Allocate a subscription rental. If the subscription does not allow choosing an item,
        this will raise a ValueError. Otherwise behaves like `rent` but counts against the subscription."""
        if not self.subscription:
            raise ValueError("Customer has no subscription")
        if not self.subscription.params.option_to_choose_rental:
            raise ValueError("Subscription does not allow choosing rental items")
        return self.rent(item, days)


@dataclass
class Rental_Object:
    """Represents an object available for rent."""
    id: str
    name: str
    category: str = "general"
    quality: str = "medium"
    purchase_price: float = 0.0
    # month index (integer) when the item was acquired/purchased in the simulation
    acquired_month: Optional[int] = None
    is_rented: bool = False
    rented_to: Optional[Customer] = None
    due_date: Optional[date] = None
    # track IDs of customers who have rented this item (unique)
    rental_history: List[str] = field(default_factory=list)
    # total number of times this item has been rented (counts each rental event)
    times_rented: int = 0

    def rent_to(self, customer: Customer, days: int) -> float:
        """Mark the object as rented to `customer` for `days` days.

        Returns the subscription price (charged per month).
        Raises ValueError if the item is already rented or days <= 0.
        """
        if self.is_rented:
            raise ValueError("Item already rented")
        if days <= 0:
            raise ValueError("days must be positive")
        self.is_rented = True
        self.rented_to = customer
        self.due_date = date.today() + timedelta(days=days)
        # track this customer in rental history (store customer id)
        if customer.id not in self.rental_history:
            self.rental_history.append(customer.id)
        # increment total rentals counter (counts each rental event)
        self.times_rented += 1
        # charge subscription price
        if customer.subscription:
            return round(customer.subscription.params.price, 2)
        return 0.0

    def return_item(self) -> float:
        """Return the item. No late fees are tracked (as per current spec).

        Returns 0.0 (late fee logic removed per current requirements).
        """
        if not self.is_rented:
            raise ValueError("Item is not currently rented")
        # clear rental state
        self.is_rented = False
        self.rented_to = None
        self.due_date = None
        return 0.0
