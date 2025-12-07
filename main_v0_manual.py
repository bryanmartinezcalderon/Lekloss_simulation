"""
Simulation framework for rental subscription service.

Runs a monthly cadence simulation starting with no customers or rental objects.
Each month:
- Generate new customers with a configurable probability
- Assign customers to one of the 4 subscription types
- Create rental objects with quality-based random prices
- Track revenue and costs
"""

import random
from datetime import date, timedelta
from rental import Customer, Rental_Object, Subscription_Service


# Configuration
MONTHS_TO_SIMULATE = 12  # total months to run the simulation
NEW_CUSTOMER_PROBABILITY = 0.3  # probability of generating a new customer each month
CUSTOMER_GENERATION_ATTEMPTS_PER_MONTH = 10  # allow up to this many customers per month
PRICE_RANGES = {
    "high": (1200.0, 3500.0),      # high-quality items cost more
    "medium": (700.0, 1200.0),     # medium-quality items cost less
    "basic": (400.0, 700.0),      # basic-quality items cost the least
}

# Optional overrides for subscription parameters (keys are Subscription_Service names).
# rental_period_days, max_rentals_per_period, option_to_choose_rental, quality_of_rental_product, price
#    NO_SUBSCRIPTION = (0, 1, True, "high", 400.0)
#    BASIC = (30, 1, False, "basic", 150.0)
#    MEDIUM = (30, 2, False, "medium", 200.0)
#    PREMIUM = (30, 20, True, "high", 400.0)
# Example:
# SUBSCRIPTION_OVERRIDES = {
#     "BASIC": {"price": 129.0, "max_rentals_per_period": 2},
# }
# Leave empty to use defaults defined in `rental.py`.
SUBSCRIPTION_OVERRIDES = {}

# Operational cost config (shipping + optional damage costs per shipped rental)
SHIPPING_COST_RANGE = (100, 200)        # random shipping cost per shipped item
DAMAGE_PROBABILITY = 0.1                # chance a shipped item is damaged
DAMAGE_COST_RANGE = (10.0, 80.0)        # cost range if damage occurs


class RentalSimulation:
    """Manages a monthly rental subscription simulation."""

    def __init__(self, seed: int = 42):
        """Initialize the simulation with optional random seed."""
        if seed is not None:
            random.seed(seed)
        # apply subscription overrides from configuration, if any
        for name, override in SUBSCRIPTION_OVERRIDES.items():
            try:
                member = Subscription_Service[name]
            except KeyError:
                continue
            for k, v in override.items():
                if hasattr(member.params, k):
                    setattr(member.params, k, v)
        self.customers: list[Customer] = []
        self.rental_objects: list[Rental_Object] = []
        self.current_month = 0
        self.monthly_stats = []
        self.cumulative_profit = 0.0

    def generate_new_customer(self) -> Customer | None:
        """Generate a new customer and assign a subscription type.
        
        Returns the new Customer or None if no customer is generated.
        """
        if random.random() > NEW_CUSTOMER_PROBABILITY:
            return None
        
        customer_id = f"cust_{len(self.customers) + 1}"
        customer_name = f"Customer_{len(self.customers) + 1}"
        customer = Customer(id=customer_id, name=customer_name)
        
        # Assign one of the 4 subscription types randomly
        subscription = random.choice(list(Subscription_Service))
        customer.start_subscription(subscription)
        
        self.customers.append(customer)
        return customer

    def create_rental_object(self, quality: str) -> Rental_Object:
        """Create a new rental object with random purchase price based on quality."""
        item_id = f"item_{len(self.rental_objects) + 1}"
        item_name = f"Rental_{quality}_{len(self.rental_objects) + 1}"
        
        # Random price within the range for the quality level
        price_range = PRICE_RANGES.get(quality, (50.0, 150.0))
        purchase_price = round(random.uniform(price_range[0], price_range[1]), 2)
        
        item = Rental_Object(
            id=item_id,
            name=item_name,
            category="general",
            quality=quality,
            purchase_price=purchase_price,
            acquired_month=self.current_month,
        )
        
        self.rental_objects.append(item)
        return item

    def assign_rental_to_customer(self, customer: Customer) -> bool:
        """Assign an available rental object to a customer.
        
        If no suitable rental object exists, create one based on subscription quality.
        Returns True if assignment was successful, False otherwise.
        """
        # Find an available rental object the customer hasn't rented before
        available_items = [
            item for item in self.rental_objects
            if not item.is_rented and customer.id not in item.rental_history
        ]
        
        if not available_items:
            # No available item; create a new one matching subscription quality
            quality = customer.subscription.params.quality_of_rental_product
            item = self.create_rental_object(quality)
        else:
            item = random.choice(available_items)
        
        # Rent the item for 1 month (30 days)
        try:
            cost = customer.rent(item, days=30)
            return True
        except ValueError:
            # Customer has hit subscription limit
            return False

    def run_month(self) -> dict:
        """Simulate one month of activity.
        
        Returns a dict with statistics for the month.
        """
        self.current_month += 1
        month_revenue = 0.0
        # purchase costs are summed (simplified one-time acquisition cost)
        month_purchase_costs = 0.0
        # operational (shipping + damage) costs accumulated per-month
        operational_shipping = 0.0
        operational_damage = 0.0
        new_customers = 0
        new_items = 0
        rentals_issued = 0
        
        # Attempt to generate new customer(s) — try multiple times per month
        for _ in range(CUSTOMER_GENERATION_ATTEMPTS_PER_MONTH):
            new_customer = self.generate_new_customer()
            if new_customer:
                new_customers += 1
        
        # Assign rentals to all active customers
        for customer in self.customers:
            # Refresh subscription period if needed
            customer._refresh_subscription_period()
            
            # If customer has rental slots available, try to assign a rental
            if customer.rentals_this_period < customer.subscription.params.max_rentals_per_period:
                if self.assign_rental_to_customer(customer):
                    rentals_issued += 1
                    # Revenue from this rental
                    month_revenue += customer.subscription.params.price

                    # Add shipping cost for each shipped rental
                    ship = round(random.uniform(SHIPPING_COST_RANGE[0], SHIPPING_COST_RANGE[1]), 2)
                    operational_shipping += ship

                    # Possible damage cost
                    if random.random() < DAMAGE_PROBABILITY:
                        dmg = round(random.uniform(DAMAGE_COST_RANGE[0], DAMAGE_COST_RANGE[1]), 2)
                        operational_damage += dmg
        
        # Return all rented items at end of month
        for customer in self.customers:
            items_to_return = [item for item in self.rental_objects if item.rented_to and item.rented_to.id == customer.id]
            for item in items_to_return:
                item.return_item()
        
        # Sum purchase costs only for items acquired in the current month
        month_purchase_costs = sum(
            item.purchase_price for item in self.rental_objects
            if item.acquired_month == self.current_month
        )

        # Total month costs = purchases + operational costs (shipping + damages)
        month_costs = month_purchase_costs + operational_shipping + operational_damage

        month_profit = month_revenue - month_costs

        # update cumulative profit
        self.cumulative_profit += month_profit

        # total asset value (sum of purchase prices of all assets)
        total_asset_value = sum(item.purchase_price for item in self.rental_objects)

        stats = {
            "month": self.current_month,
            "new_customers": new_customers,
            "total_customers": len(self.customers),
            "new_items": len([i for i in self.rental_objects if len(i.rental_history) > 0]),
            "total_items": len(self.rental_objects),
            "rentals_issued": rentals_issued,
            "revenue": round(month_revenue, 2),
            "purchase_costs": round(month_purchase_costs, 2),
            "shipping_costs": round(operational_shipping, 2),
            "damage_costs": round(operational_damage, 2),
            "costs": round(month_costs, 2),
            "profit": round(month_profit, 2),
            "cumulative_profit": round(self.cumulative_profit, 2),
            "asset_value": round(total_asset_value, 2),
        }
        
        self.monthly_stats.append(stats)
        return stats

    def run_simulation(self, months: int = MONTHS_TO_SIMULATE) -> None:
        """Run the simulation for the specified number of months."""
        for _ in range(months):
            stats = self.run_month()
            print(f"Month {stats['month']}: "
                f"Customers={stats['total_customers']}, "
                f"Items={stats['total_items']}, "
                f"Revenue=${stats['revenue']:.2f}, "
                f"Costs=${stats['costs']:.2f}, "
                f"Profit=${stats['profit']:.2f}, "
                f"CumulativeProfit=${stats['cumulative_profit']:.2f}, "
                f"AssetValue=${stats['asset_value']:.2f}")

    def print_summary(self) -> None:
        """Print a summary of the entire simulation."""
        if not self.monthly_stats:
            print("No simulation data available.")
            return
        
        total_revenue = sum(s["revenue"] for s in self.monthly_stats)
        total_costs = sum(s["costs"] for s in self.monthly_stats)
        total_profit = sum(s["profit"] for s in self.monthly_stats)
        
        print("\n" + "="*60)
        print("SIMULATION SUMMARY")
        print("="*60)
        print(f"Total Months Simulated: {self.current_month}")
        print(f"Final Customer Count: {len(self.customers)}")
        print(f"Final Item Count: {len(self.rental_objects)}")
        print(f"Total Revenue: ${total_revenue:.2f}")
        print(f"Total Costs: ${total_costs:.2f}")
        print(f"Total Profit: ${total_profit:.2f}")
        print("="*60)
        
        # Detailed rental objects report
        print("\nRENTAL OBJECTS DETAIL")
        print("-"*60)
        if not self.rental_objects:
            print("No rental objects were created.")
        else:
            # build a lookup for customer id -> name
            customer_name_by_id = {c.id: c.name for c in self.customers}
            for item in self.rental_objects:
                if item.rental_history:
                    history_entries = [f"{cid}({customer_name_by_id.get(cid,'?')})" for cid in item.rental_history]
                    history = ", ".join(history_entries)
                else:
                    history = "<none>"
                #print(f"ID: {item.id} | Name: {item.name} | Quality: {item.quality} | Purchase: ${item.purchase_price:.2f} | Acquired month: {item.acquired_month} | Times rented: {item.times_rented}")
                #print("-"*60)


if __name__ == "__main__":
    sim = RentalSimulation(seed=42)
    sim.run_simulation(months=MONTHS_TO_SIMULATE)
    sim.print_summary()
