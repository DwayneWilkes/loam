"""Task 1.1 — package scaffold.

Acceptance: world-config/Config schema validation/Valid config loads (partial:
package importable; the full scenario lands with Task 2.1).
"""


def test_package_importable_with_version():
    import loam

    assert isinstance(loam.__version__, str) and loam.__version__
