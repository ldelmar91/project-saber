"""The chat agent (M4): its tools, the Tier 2 SQL guard and, later, its loop.

Design doc section 9. The agent reads the warehouse only through `connect_readonly`, whose
connection can't reach files, change settings or attach other databases.
"""
