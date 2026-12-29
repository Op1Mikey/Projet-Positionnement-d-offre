import pytest

from frontend.components.charts_v2 import (
    OPERATOR_COLORS,
    create_price_trend_chart,
    create_top_internet_chart,
    create_top_price_chart,
)


def offer(name, operator, price, internet):
    return {
        "name": name,
        "operator": operator,
        "price_ariary": price,
        "internet_mb": internet,
    }


OFFERS = [
    offer("Pack C", "ORANGE", 5000, 3000),
    offer("Pack A", "YAS", 1000, 500),
    offer("Pack B", "AIRTEL", 2000, 1024),
    offer("Pack D", "YAS", 9000, 8000),
]


def test_horizontal_bars_for_three_operators():
    fig = create_price_trend_chart(OFFERS)

    assert [t.name for t in fig.data] == ["YAS", "AIRTEL", "ORANGE"]
    for trace in fig.data:
        assert trace.type == "bar"
        assert trace.orientation == "h"
        assert trace.marker.color == OPERATOR_COLORS[trace.name]


def test_offers_sorted_by_ascending_price():
    fig = create_price_trend_chart(OFFERS)

    assert list(fig.layout.yaxis.categoryarray) == [
        "Pack A · YAS",
        "Pack B · AIRTEL",
        "Pack C · ORANGE",
        "Pack D · YAS",
    ]
    assert fig.layout.yaxis.autorange is True


def test_hover_contains_name_operator_and_volume():
    airtel = create_price_trend_chart(OFFERS).data[1]

    assert list(airtel.customdata[0]) == ["Pack B", "AIRTEL", 1024]
    assert "%{customdata[2]} Mo" in airtel.hovertemplate

def test_offers_without_internet_volume_are_displayed():
    offers = [
        offer("Ye’low 100", "YAS", 100, None),
        offer("Pack A", "YAS", 1000, 500),
    ]

    fig = create_price_trend_chart(offers)

    assert list(fig.layout.yaxis.categoryarray) == [
        "Ye’low 100 · YAS",
        "Pack A · YAS",
    ]

    assert list(fig.data[0].x) == [100, 1000]
    assert fig.data[0].customdata[0][2] == "Non renseigné"


@pytest.mark.parametrize("value", [None, 0, -5, "abc", float("inf")])
@pytest.mark.parametrize("field", ["price_ariary"])
def test_invalid_values_are_excluded(field, value):
    invalid = offer("Invalide", "AIRTEL", 2000, 1024) | {field: value}

    fig = create_price_trend_chart([OFFERS[1], invalid])

    assert list(fig.layout.yaxis.categoryarray) == ["Pack A · YAS"]

@pytest.mark.parametrize("value", [0, -5, "abc", float("inf")])
def test_invalid_internet_volumes_are_excluded(value):
    invalid = offer("Invalide", "AIRTEL", 2000, value)

    fig = create_price_trend_chart([OFFERS[1], invalid])

    assert list(fig.layout.yaxis.categoryarray) == ["Pack A · YAS"]


@pytest.mark.parametrize(
    "offers", [[], [{"name": "X"}], [offer("X", "YAS", None, 0)]]
)
def test_no_usable_data_returns_none(offers):
    assert create_price_trend_chart(offers) is None


def test_homonymous_offers_keep_separate_bars():
    fig = create_price_trend_chart([
        offer("Pass", "YAS", 1000, 500),
        offer("Pass", "YAS", 2000, 900),
        offer("Pass", "YAS", 3000, 900),
    ])

    assert len(set(fig.layout.yaxis.categoryarray)) == 3


@pytest.mark.parametrize(
    "create, expected",
    [
        (create_top_price_chart, [1000, 2000, 5000, 9000]),
        (create_top_internet_chart, [8000, 3000, 1024, 500]),
    ],
)
def test_top_charts_unchanged(create, expected):
    fig = create(OFFERS)

    assert fig.data[0].orientation == "h"
    assert list(fig.data[0].x) == expected
    assert fig.layout.height == 300


def many_offers(count):
    """Offres fictives, volontairement fournies du prix le plus haut au plus bas."""

    operators = ["YAS", "AIRTEL", "ORANGE"]

    return [
        offer(f"Offre {i}", operators[i % 3], i * 100, 100)
        for i in range(count, 0, -1)
    ]


def shown_prices(fig):
    return sorted(price for trace in fig.data for price in trace.x)


def test_default_shows_15_cheapest_offers():
    fig = create_price_trend_chart(many_offers(71))

    assert shown_prices(fig) == [i * 100 for i in range(1, 16)]
    assert fig.layout.height == 550


@pytest.mark.parametrize(
    "limit, expected", [(15, 15), (30, 30), (50, 50), (None, 71)]
)
def test_limit_keeps_cheapest_offers_in_order(limit, expected):
    fig = create_price_trend_chart(many_offers(71), limit=limit)

    assert shown_prices(fig) == [i * 100 for i in range(1, expected + 1)]
    assert [
        int(label.split(" · ")[0].removeprefix("Offre "))
        for label in fig.layout.yaxis.categoryarray
    ] == list(range(1, expected + 1))


def test_limit_applies_to_already_filtered_offers():
    yas_only = [o for o in many_offers(71) if o["operator"] == "YAS"]

    fig = create_price_trend_chart(yas_only)

    assert [trace.name for trace in fig.data] == ["YAS"]
    assert shown_prices(fig) == sorted(o["price_ariary"] for o in yas_only)[:15]


def test_invalid_offers_do_not_count_towards_limit():
    invalid = [offer("Invalide", "YAS", 0, 100)] * 20

    fig = create_price_trend_chart(invalid + many_offers(20))

    assert len(shown_prices(fig)) == 15


def test_fewer_than_15_offers_are_all_shown():
    fig = create_price_trend_chart(many_offers(4))

    assert len(shown_prices(fig)) == 4
    assert fig.layout.height == 360
