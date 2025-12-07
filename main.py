"""
Simulation framework for rental subscription service.

Runs a monthly cadence simulation starting with no customers or rental objects.
Each month:
- Generate new customers with a configurable probability
- Assign customers to one of the 4 subscription types
- Create rental objects with quality-based random prices
- Track revenue and costs
"""

import math
import random
from datetime import date, timedelta
from rental import Customer, Rental_Object, Subscription_Service
import matplotlib.pyplot as plt


# Configuration
MONTHS_TO_SIMULATE = 6  # total months to run the simulation

# Per-subscription base probabilities (used for customer generation and price weighting)
SUBSCRIPTION_PROBABILITIES = {
    "NO_SUBSCRIPTION": 0.10,
    "BASIC": 0.30,
    "MEDIUM": 0.20,
    "PREMIUM": 0.15,
}

# Anchor prices for weighting (from defaults in `rental.py`)
SUBSCRIPTION_PRICE_ANCHORS = {s.name: s.params.price for s in Subscription_Service}

# Overall probability of generating a customer per attempt
CUSTOMER_GENERATION_BASE_PROBABILITY = min(0.95, sum(SUBSCRIPTION_PROBABILITIES.values()))
CUSTOMER_GENERATION_ATTEMPTS_PER_MONTH = 10  # allow up to this many customers per month
CHURN_RATE_OF_CUSTOMERS = 0.10              # attempt churn for ~10% of existing customers per month
CHURN_PROBABILITY_PER_ATTEMPT = 0.5         # probability that a churn attempt removes a customer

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

    def _compute_subscription_weight(self, subscription: Subscription_Service) -> float:
        """Compute weighted probability for a subscription using price-sensitive inverse curve."""
        base_prob = SUBSCRIPTION_PROBABILITIES.get(subscription.name, 0.0)
        if base_prob <= 0:
            return 0.0

        anchor_price = SUBSCRIPTION_PRICE_ANCHORS.get(subscription.name, subscription.params.price or 1.0)
        current_price = max(subscription.params.price, 1e-6)

        # Inverse weighting: cheaper than anchor => higher weight, more expensive => lower weight
        raw_weight = base_prob * (anchor_price / current_price)

        # Clamp to avoid collapsing to zero or exploding
        min_weight = 0.1 * base_prob
        max_weight = 2.0 * base_prob
        return max(min_weight, min(max_weight, raw_weight))

    def generate_new_customer(self) -> Customer | None:
        """Generate a new customer and assign a subscription type with per-tier probabilities.
        
        Returns the new Customer or None if no customer is generated for this attempt.
        """
        if random.random() > CUSTOMER_GENERATION_BASE_PROBABILITY:
            return None
        
        customer_id = f"cust_{len(self.customers) + 1}"
        customer_name = f"Customer_{len(self.customers) + 1}"
        customer = Customer(id=customer_id, name=customer_name)
        # track creation month so one-month products can expire next cycle
        customer.created_month = self.current_month
        
        subscriptions = list(Subscription_Service)
        weights = [self._compute_subscription_weight(s) for s in subscriptions]
        if not any(weights):
            return None

        subscription = random.choices(subscriptions, weights=weights, k=1)[0]
        customer.start_subscription(subscription)
        
        self.customers.append(customer)
        return customer

    def _churn_random_customer(self) -> bool:
        """Randomly remove a customer; returns True if one was removed."""
        if not self.customers:
            return False
        customer = random.choice(self.customers)

        # Return any items currently rented by this customer before removal
        for item in [i for i in self.rental_objects if i.rented_to and i.rented_to.id == customer.id]:
            item.return_item()

        self.customers.remove(customer)
        return True

    def _expire_one_month_products(self) -> int:
        """Expire customers on one-month products (NO_SUBSCRIPTION). Returns count removed."""
        removed = 0
        remaining = []
        for customer in self.customers:
            created_month = getattr(customer, "created_month", None)
            if customer.subscription == Subscription_Service.NO_SUBSCRIPTION and created_month is not None and created_month < self.current_month:
                removed += 1
                # Ensure any items are returned
                for item in [i for i in self.rental_objects if i.rented_to and i.rented_to.id == customer.id]:
                    item.return_item()
            else:
                remaining.append(customer)
        self.customers = remaining
        return removed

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
        churned_customers = 0
        new_items = 0
        rentals_issued = 0
        
        # Attempt to generate new customer(s) — try multiple times per month
        for _ in range(CUSTOMER_GENERATION_ATTEMPTS_PER_MONTH):
            new_customer = self.generate_new_customer()
            if new_customer:
                new_customers += 1

        # Auto-expire one-month products (NO_SUBSCRIPTION) after their month ends
        churned_customers += self._expire_one_month_products()

        # Attempt churn events
        churn_attempts = math.ceil(len(self.customers) * CHURN_RATE_OF_CUSTOMERS)
        for _ in range(churn_attempts):
            if random.random() < CHURN_PROBABILITY_PER_ATTEMPT:
                if self._churn_random_customer():
                    churned_customers += 1
        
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
            "churned_customers": churned_customers,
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
            #print(f"Month {stats['month']}: "
            #    f"Customers={stats['total_customers']}, "
            #    f"Items={stats['total_items']}, "
            #    f"Revenue=${stats['revenue']:.2f}, "
            #    f"Costs=${stats['costs']:.2f}, "
            #    f"Profit=${stats['profit']:.2f}, "
            #    f"CumulativeProfit=${stats['cumulative_profit']:.2f}, "
            #    f"AssetValue=${stats['asset_value']:.2f}")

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
        #print("\nRENTAL OBJECTS DETAIL")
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
    # Sweep prices across all subscriptions to see profitability and acquisition
    price_sweeps = {
        "BASIC": range(100, 260, 20),
        "MEDIUM": range(160, 320, 20),
        "PREMIUM": range(300, 520, 40),
        "NO_SUBSCRIPTION": range(250, 520, 40),
    }

    base_overrides = dict(SUBSCRIPTION_OVERRIDES)
    results = {name: {"prices": [], "profits": [], "customers": []} for name in price_sweeps}

    for subscription_name, sweep in price_sweeps.items():
        print(f"\n{'='*80}")
        print(f"Testing {subscription_name} price sensitivity")
        print(f"{'='*80}")

        for price in sweep:
            # Reset overrides to baseline and apply current price
            SUBSCRIPTION_OVERRIDES.clear()
            SUBSCRIPTION_OVERRIDES.update(base_overrides)
            SUBSCRIPTION_OVERRIDES[subscription_name] = {"price": float(price)}

            sim = RentalSimulation(seed=42)
            sim.run_simulation(months=MONTHS_TO_SIMULATE)
            sim.print_summary()

            total_profit = sum(s["profit"] for s in sim.monthly_stats)
            results[subscription_name]["prices"].append(price)
            results[subscription_name]["profits"].append(total_profit)
            results[subscription_name]["customers"].append(len(sim.customers))

    # Restore overrides after sweep
    SUBSCRIPTION_OVERRIDES.clear()
    SUBSCRIPTION_OVERRIDES.update(base_overrides)

    # Create plots across all subscriptions
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    markers = ['o', 's', '^', 'd']

    for (subscription_name, data), marker in zip(results.items(), markers):
        ax1.plot(data["prices"], data["profits"], marker=marker, linewidth=2, markersize=7, label=subscription_name)
        ax2.plot(data["prices"], data["customers"], marker=marker, linewidth=2, markersize=7, label=subscription_name)

    ax1.set_xlabel('Subscription Price ($)', fontsize=12)
    ax1.set_ylabel('Total Profit ($)', fontsize=12)
    ax1.set_title('Profitability vs Subscription Price', fontsize=14, fontweight='bold')
    ax1.grid(True, alpha=0.3)
    ax1.legend(title='Subscription', fontsize=10)

    ax2.set_xlabel('Subscription Price ($)', fontsize=12)
    ax2.set_ylabel('Total Customers', fontsize=12)
    ax2.set_title('Customer Acquisition vs Subscription Price', fontsize=14, fontweight='bold')
    ax2.grid(True, alpha=0.3)
    ax2.legend(title='Subscription', fontsize=10)

    plt.tight_layout()
    plt.savefig('simulation_analysis.png', dpi=150)
    print("\nPlot saved as 'simulation_analysis.png'")
    plt.show()
