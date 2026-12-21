"""Select an exact estimated fare for each indexed train stop pair."""


def fare_options(fares: dict) -> dict:
    """Keep the least expensive eligible class for each identical ride."""
    selected = {}
    for (train_code, source, destination, travel_class), amount in fares.items():
        key = (train_code, source, destination)
        choice = (amount, travel_class)
        if key not in selected or choice < selected[key]:
            selected[key] = choice
    return selected
