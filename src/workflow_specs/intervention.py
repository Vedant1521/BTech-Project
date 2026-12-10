"""Receipt-bearing locations declared by the request serializer's schema."""
from copy import deepcopy


def remove_treatment(request, schema, original, fields):
    clean = deepcopy(request)
    count = 0

    def visit(value, spec):
        nonlocal count
        if spec.get("x-intervention-receipt"):
            if value != original:
                raise ValueError("Receipt at declared delivery differs from the recorded tool result")
            for key in fields:
                if key not in value:
                    raise ValueError(f"Missing treatment field {key}")
                del value[key]
            count += 1
        elif isinstance(value, dict):
            for key, child in spec.get("properties", {}).items():
                if key in value:
                    visit(value[key], child)
        elif isinstance(value, list):
            positional = spec.get("prefixItems", ())
            for index, item in enumerate(value):
                visit(item, positional[index] if index < len(positional) else spec.get("items", {}))
    visit(clean, schema)
    if not count:
        raise ValueError("No receipt at a declared delivery")
    return clean, count


PILOT_REQUEST_SCHEMA = {"properties": {
    "memory": {"properties": {"last_receipt": {"x-intervention-receipt": True}}},
    "delivered": {"prefixItems":[{"x-intervention-receipt": True}]},
}}
