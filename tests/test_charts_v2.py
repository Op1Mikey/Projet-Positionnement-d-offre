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
    assert fig.layout.yaxis.autorange == "reversed"


def test_hover_contains_name_operator_and_volume():
    airtel = create_price_trend_chart(OFFERS).data[1]

    assert list(airtel.customdata[0]) == ["Pack B", "AIRTEL", 1024]
    assert "%{customdata[2]:,.0f} Mo" in airtel.hovertemplate


@pytest.mark.parametrize("value", [None, 0, -5, "abc", float("inf")])
@pytest.mark.parametrize("field", ["price_ariary", "internet_mb"])
def test_invalid_values_are_excluded(field, value):
    invalid = offer("Invalide", "AIRTEL", 2000, 1024) | {field: value}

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
