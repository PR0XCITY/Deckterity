from importlib import import_module


def test_package_imports() -> None:
    m = import_module("deckterity")
    assert m.__name__ == "deckterity"
