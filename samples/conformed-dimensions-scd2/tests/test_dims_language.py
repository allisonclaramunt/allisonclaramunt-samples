"""Text-language preference: filled first, then E > D > local, then SYS_A > SYS_B."""

import pytest

from dims_sample_data import load_library, sample_dimensions, versions_of


@pytest.fixture(scope="module")
def lib(load_notebook):
    return load_library(load_notebook)


@pytest.fixture(scope="module")
def dims(spark, load_notebook):
    return sample_dimensions(spark, load_notebook)


def pick(spark, lib, texts):
    df = spark.createDataFrame(texts, "LAND1 string, SPRAS string, source_system string, LANDX string")
    return {r["LAND1"]: r["LANDX"] for r in lib.pick_preferred_text(df, ["LAND1"], "LANDX").collect()}


def test_english_then_german_then_local(spark, lib):
    picked = pick(spark, lib, [
        ("AT", "D", "SYS_A", "Österreich"), ("AT", "E", "SYS_A", "Austria"),
        ("CH", "FR", "SYS_A", "Suisse"), ("CH", "D", "SYS_A", "Schweiz"),
        ("FR", "FR", "SYS_A", "France"),
    ])
    assert picked == {"AT": "Austria", "CH": "Schweiz", "FR": "France"}


def test_a_filled_text_beats_an_empty_one(spark, lib):
    picked = pick(spark, lib, [
        ("ES", "E", "SYS_A", ""), ("ES", "ES", "SYS_A", "España"),
        ("PT", "E", "SYS_A", None), ("PT", "D", "SYS_A", "Portugal"),
    ])
    assert picked == {"ES": "España", "PT": "Portugal"}


def test_english_from_sys_b_beats_german_from_sys_a(spark, lib):
    picked = pick(spark, lib, [("DE", "D", "SYS_A", "Deutschland"), ("DE", "E", "SYS_B", "Germany")])
    assert picked == {"DE": "Germany"}


def test_within_one_language_sys_a_wins(spark, lib):
    picked = pick(spark, lib, [("RO", "E", "SYS_B", "Rumania"), ("RO", "E", "SYS_A", "Romania")])
    assert picked == {"RO": "Romania"}


def test_two_local_languages_give_a_stable_pick(spark, lib):
    picked = pick(spark, lib, [("BE", "NL", "SYS_A", "Belgie"), ("BE", "FR", "SYS_A", "Belgique")])
    # The lower language code wins: FR before NL
    assert picked == {"BE": "Belgique"}


def test_country_names_in_the_sample_dimension(dims):
    country_dim, _ = dims
    names = {}
    for code in ["AT", "CH", "DE", "ES", "FR", "RO"]:
        names[code] = [r["LANDX"] for r in versions_of(country_dim, "CountryCode", code) if r["is_current"]][0]
    assert names == {
        "AT": "Austria",
        "CH": "Switzerland",
        "DE": "Germany",
        "ES": "España",
        "FR": "France",
        "RO": "Romania",
    }
