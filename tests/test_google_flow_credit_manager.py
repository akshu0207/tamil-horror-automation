from modules.production_manager.google_flow_credit_manager import parse_credit_balance


def test_parse_explicit_text_balance():
    assert parse_credit_balance("Available credits: 26") == 26


def test_parse_json_balance():
    assert parse_credit_balance('{"available_credits": 26}') == 26


def test_parse_nested_json_balance():
    assert parse_credit_balance('{"account": {"credits_remaining": 4}}') == 4


def test_ambiguous_output_is_not_assumed_to_be_zero():
    assert parse_credit_balance("You have credits and usage history") is None


def test_negative_or_boolean_json_balance_is_rejected():
    assert parse_credit_balance('{"balance": -2}') is None
    assert parse_credit_balance('{"balance": true}') is None
