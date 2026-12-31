"""Parsing shared by the offline build and collectors."""
import json
import math
from datetime import datetime, timezone


class DuplicateKey(ValueError):
    """Two JSON members decoded to the same key."""


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKey('Duplicate JSON key')
        result[key] = value
    return result


def finite_number(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError('Non-finite JSON number')
    return value


def strict_json(text):
    return json.loads(text, object_pairs_hook=unique_object,
                      parse_constant=finite_number, parse_float=finite_number)


def instant(value):
    """Require the collector's exact UTC seconds format, including a real calendar date."""
    if not isinstance(value, str) or not value.endswith('Z'):
        raise ValueError('Expected UTC timestamp')
    parsed = datetime.fromisoformat(value[:-1])
    if parsed.isoformat(timespec='seconds') + 'Z' != value or parsed.tzinfo is not None:
        raise ValueError('Invalid UTC timestamp')
    return parsed.replace(tzinfo=timezone.utc)
