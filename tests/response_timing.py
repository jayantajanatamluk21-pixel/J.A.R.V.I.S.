from functools import wraps
from time import perf_counter


def report_response_time(test_func):
    @wraps(test_func)
    def wrapper(*args, **kwargs):
        started_at = perf_counter()
        try:
            return test_func(*args, **kwargs)
        finally:
            elapsed = perf_counter() - started_at
            print(f"{test_func.__name__} response time: {elapsed:.3f}s")

    return wrapper
