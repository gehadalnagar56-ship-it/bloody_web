"""Reference reads that more than one part needs. Owner: the data part.

Keep this small. Anything that only one page needs belongs in that part's
routes.py, so this file stays the shared contract instead of a dumping ground.
"""


def list_organizations(connection):
    """Every hospital and every donation centre, for the public directory."""
    hospitals = connection.execute(
        "SELECT hospital_id AS id, hospital_name AS name, city, address FROM Hospitals"
    ).fetchall()
    banks = connection.execute(
        "SELECT bank_id AS id, bank_name AS name, city, address FROM Banks"
    ).fetchall()
    return {
        "hospitals": [dict(row) for row in hospitals],
        "banks": [dict(row) for row in banks],
    }
