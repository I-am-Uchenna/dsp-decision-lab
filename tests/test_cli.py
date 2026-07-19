import json

from dsp_decision_lab.cli import build_parser, main


def test_parser_requires_a_command() -> None:
    parser = build_parser()
    args = parser.parse_args(["load-test", "--decisions", "5"])
    assert args.command == "load-test"
    assert args.decisions == 5


def test_load_test_command_is_json_serializable(capsys) -> None:
    assert main(["load-test", "--decisions", "5"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decisions"] == 5
    assert payload["latency_p99_us"] >= payload["latency_p50_us"]
