"""Prices and discounts module of Centinela.

Detects cost rises without a price adjustment, out-of-policy discounts, prices different from the
list and below-cost sales; builds the Decision Package with a price model (elasticity) and leaves the
decision to the human. Produces the shared contracts of `contracts/` (Alert, RecordedQuery,
DecisionPackage); it defines no contracts of its own. Guide: docs/modulo-precios.md
"""
