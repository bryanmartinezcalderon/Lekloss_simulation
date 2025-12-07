# Rental Subscription Simulation

This project simulates a rental subscription business with four subscription tiers (including a one-month pay-as-you-go option). It models monthly customer acquisition, churn, automatic asset creation, revenue and cost tracking (shipping/damage), and price-sensitivity sweeps across tiers. The simulation outputs profitability and customer count plots to visualize how pricing and churn dynamics affect the business over time.

Key pieces:
- `rental.py`: core dataclasses for `Customer`, `Rental_Object`, and `Subscription_Service` (mutable params per tier).
- `main.py`: monthly simulation loop with per-tier customer generation, churn (including one-month auto-expiry for no-subscription), operational costs, cumulative profit tracking, and multi-tier price sweeps with matplotlib plots.

Run the simulation: `python main.py`

Run tests (if added): `pytest`
