import plotly.io as pio
import pytest


@pytest.fixture(autouse=True, scope="session")
def no_plotly_rendering():
    # Outside a notebook plotly's default renderer opens figures in a web browser.
    # An empty renderer makes fig.show() a no-op, so tests don't open browser tabs.
    original = pio.renderers.default
    pio.renderers.default = ""
    yield
    pio.renderers.default = original
