"""Regression tests for generic future-technology questions being misrouted as market forecasts."""
import powers


def test_general_future_technology_question_is_not_a_market_forecast():
    assert powers._known_market_subject("future technologies", "predict future technologies") is False
    assert powers._market_orders("predict future technologies", "predict future technologies") is None


def test_known_crypto_subject_is_accepted():
    assert powers._known_market_subject("bitcoin", "predict bitcoin") is True
    action = powers._market_orders("predict bitcoin", "predict bitcoin")
    assert action is not None
    assert "swarm council" in action.describe.lower()


def test_known_index_subject_is_accepted():
    assert powers._known_market_subject("nifty", "forecast nifty on 1d") is True


def test_unknown_multiword_subject_does_not_become_ticker():
    assert powers._known_market_subject("ancient symbols", "predict ancient symbols") is False


def test_unknown_forecast_does_not_open_market_swarm_or_browser():
    assert powers.parse("predict future technologies") is None


def test_generic_action_error_is_not_mislabeled_as_browser_fault():
    from urllib.error import HTTPError

    def missing_endpoint():
        raise HTTPError("https://example.invalid/", 404, "Not Found", hdrs=None, fp=None)

    result = powers._web(missing_endpoint)()
    assert result.startswith("Request failed (HTTP 404):")
    assert "Browser fault" not in result
