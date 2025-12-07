from datetime import date, timedelta

import pytest

from rental import Rental_Object, Customer


def test_rent_and_return_no_late():
    cust = Customer("c1", "Alice")
    item = Rental_Object("i1", "Bike", daily_rate=10.0)
    cost = cust.rent(item, 3)
    assert cost == 30.0
    assert item.is_rented is True
    fee = cust.return_item(item)
    assert fee == 0.0
    assert item.is_rented is False


def test_late_return_fee():
    cust = Customer("c2", "Bob")
    item = Rental_Object("i2", "Kayak", daily_rate=20.0)
    cust.rent(item, 1)
    # simulate being 2 days late
    item.due_date = date.today() - timedelta(days=2)
    fee = cust.return_item(item)
    assert fee == round(2 * 20.0 * 1.5, 2)
    assert item.is_rented is False
