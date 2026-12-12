import pytest

from safe_math import safe_eval


def test_basic_arithmetic():
    assert safe_eval("2 + 2 * 3") == 8
    assert safe_eval("math.sqrt(144) * 12") == 144
    assert safe_eval("10 / 4") == 2.5


@pytest.mark.parametrize("bad", [
    "__import__('os').system('id')", "open('/etc/passwd')", "().__class__.__bases__",
    "9**9**9", "2**100000", "x + 1", "[1,2,3]", "1" * 300,
])
def test_rejects_unsafe_or_unsupported(bad):
    with pytest.raises((ValueError, SyntaxError, TypeError)):
        safe_eval(bad)
