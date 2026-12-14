import plotly.express as px
import pytest

import gurobi_logtools as glt


@pytest.fixture
def k16x240_results():
    return glt.parse("data/*k16x240*.log")


def test_plot_summary(k16x240_results):
    glt.plot(k16x240_results.summary(), type="box")


def test_plot_nodelog(k16x240_results):
    glt.plot(k16x240_results.progress("nodelog"), y="Gap", color="Log", type="line")


def test_register_custom_palette():
    palette = ("#DD2113", "#4E5059", "#00ff00")
    glt.register_custom_palette("test", palette)
    retrieved = glt.colors._get_palette("Custom", "test")
    assert list(palette) == list(retrieved)


def test_reset_custom_palette():
    palette = ("#DD2113", "#4E5059", "#00ff00")
    glt.register_custom_palette("test", palette)
    glt.reset_custom_palettes()
    retrieved = glt.colors._get_palette("Custom", "test")
    assert retrieved == px.colors.qualitative.Plotly


def test_plot_color_categorical(k16x240_results):
    # Seed is numeric, so it would map to a continuous colour scale (a single trace)
    # unless it is converted to a categorical, giving one trace per seed.
    summary = k16x240_results.summary()
    glt.plot(
        summary,
        type="scatter",
        x="Runtime",
        y="Runtime",
        color="Seed",
        color_categorical=True,
    )
    fig = glt.get_plotly_fig()
    assert len(fig.data) == summary["Seed"].nunique() > 1
