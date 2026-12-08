"""The assistant of the user's subscription answers the DEEP queue (src/deep/agent.py)."""
import json
import sys

from src.deep import agent, llm


def _request(q, key, stage):
    (q / f"{key}.request.json").write_text(json.dumps({"key": key, "stage": stage, "system": "s", "user": "u"}),
                                           encoding="utf-8")


def _fake_assistant(tmp_path, monkeypatch, q):
    """A stand-in program that answers every request it is told about and records its arguments."""
    script = tmp_path / "fake_agent.py"
    script.write_text(
        "import sys, re, pathlib, json, os\n"
        "text = sys.stdin.read()\n"
        f"q = pathlib.Path({str(q)!r})\n"
        "for name in re.findall(r'- (\\S+)\\.request\\.json', text):\n"
        "    (q / f'{name}.response.json').write_text('{}')\n"
        f"open({str(tmp_path / 'calls.txt')!r}, 'a').write(' '.join(sys.argv[1:]) + ' key=' + os.getenv('OPENAI_API_KEY', '-') + '\\n')\n",
        encoding="utf-8")
    cfg = json.loads(json.dumps(agent.load()))
    cfg["agents"]["codex"]["args"] = [str(script), "-m", "{model}"]
    agent.load.cache_clear()
    monkeypatch.setattr(agent, "load", lambda: cfg)
    monkeypatch.setattr(agent, "chosen", lambda: "codex")
    monkeypatch.setattr(agent, "executable", lambda name: sys.executable)
    monkeypatch.setattr(llm, "backend", lambda: "skill")
    monkeypatch.setattr(llm, "queue_dir", lambda: q)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-be-used")
    return cfg


def test_cheap_model_for_readings_better_one_for_the_rest_and_no_api_key(tmp_path, monkeypatch):
    q = tmp_path / "queue"
    q.mkdir()
    cfg = _fake_assistant(tmp_path, monkeypatch, q)
    _request(q, "a1", "reading:0001:0")
    _request(q, "a2", "news:DECK")
    _request(q, "b1", "thesis:DECK")
    _request(q, "b2", "review:FHI:2026-12-05")

    assert agent.answer_queue(echo=lambda s: None) == 4
    calls = (tmp_path / "calls.txt").read_text().splitlines()
    light, strong = cfg["agents"]["codex"]["models"]["light"], cfg["agents"]["codex"]["models"]["strong"]
    assert [c.split()[1] for c in calls] == [light, strong]
    assert all(c.endswith("key=-") for c in calls)      # the subscription, never a paid key
    assert agent.unanswered() == []


def test_the_step_runs_again_until_the_queue_is_empty(tmp_path, monkeypatch):
    q = tmp_path / "queue"
    q.mkdir()
    cfg = _fake_assistant(tmp_path, monkeypatch, q)
    cfg["max_rounds"] = 2
    runs = []

    def step():                       # like DEEP: picks up the answers and asks the next stage once
        runs.append(1)
        for r in q.glob("*.response.json"):
            r.unlink()
            r.with_name(r.name.replace(".response.json", ".request.json")).unlink()
        if len(runs) == 1:
            _request(q, "r1", "reading:0001:0")
        elif len(runs) == 2:
            _request(q, "t1", "thesis:DECK")

    agent.run_until_answered(step, echo=lambda s: None)
    assert len(runs) == 3 and not list(q.iterdir())


def test_codex_sends_each_document_fragment_to_stdin_and_only_queues_json_objects(tmp_path, monkeypatch):
    q = tmp_path / "queue"
    q.mkdir()
    cfg = _fake_assistant(tmp_path, monkeypatch, q)
    script = tmp_path / "last_message.py"
    script.write_text(
        "import pathlib, sys\n"
        "prompt = sys.stdin.read()\n"
        "assert 'Instrucciones:\\ns' in prompt\n"
        "assert (('literal accepted' in prompt) != ('literal rejected' in prompt))\n"
        "value = '{\"facts\": [\"literal accepted\"]}' if 'literal accepted' in prompt else '[]'\n"
        "pathlib.Path(sys.argv[1]).write_text(value, encoding='utf-8')\n",
        encoding="utf-8",
    )
    cfg["agents"]["codex"]["args"] = [str(script), "{output}"]
    for key in ("accepted", "rejected"):
        (q / f"{key}.request.json").write_text(json.dumps({"key": key, "stage": "reading:1:0", "system": "s",
                                                          "user": f"literal {key}"}), encoding="utf-8")

    assert agent.answer_queue(echo=lambda s: None) == 1
    assert json.loads((q / "accepted.response.json").read_text(encoding="utf-8")) == {"facts": ["literal accepted"]}
    assert [entry.name for entry in agent.unanswered()] == ["rejected.request.json"]


def test_without_llm_nothing_is_launched(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "backend", lambda: "none")
    assert agent.answer_queue(echo=lambda s: None) == 0


def test_antigravity_passes_prompt_as_arg_with_hydrogen_and_neon_models_and_strips_gemini_keys(tmp_path, monkeypatch):
    q = tmp_path / "queue"
    q.mkdir()
    script = tmp_path / "fake_agy.py"
    script.write_text(
        "import sys, re, pathlib, os\n"
        "argv = sys.argv[1:]\n"
        "model = argv[argv.index('--model') + 1]\n"
        "prompt_text = argv[argv.index('-p') + 1]\n"
        f"q = pathlib.Path({str(q)!r})\n"
        "for name in re.findall(r'- (\\S+)\\.request\\.json', prompt_text):\n"
        "    (q / f'{name}.response.json').write_text('{}')\n"
        f"open({str(tmp_path / 'agy_calls.txt')!r}, 'a').write("
        "f\"{model} gemini={os.getenv('GEMINI_API_KEY', '-')} google={os.getenv('GOOGLE_API_KEY', '-')}\\n\")\n",
        encoding="utf-8",
    )
    agent.load.cache_clear()
    cfg = json.loads(json.dumps(agent.load()))
    assert cfg["agents"]["antigravity"]["models"] == {
        "light": "gemini-4-hydrogen-medium",
        "strong": "gemini-4-neon-medium",
    }
    cfg["agents"]["antigravity"]["args"] = [str(script), "--model", "{model}", "-p", "{prompt}"]
    monkeypatch.setattr(agent, "load", lambda: cfg)
    monkeypatch.setattr(agent, "chosen", lambda: "antigravity")
    monkeypatch.setattr(agent, "executable", lambda name: sys.executable)
    monkeypatch.setattr(llm, "backend", lambda: "skill")
    monkeypatch.setattr(llm, "queue_dir", lambda: q)
    monkeypatch.setenv("GEMINI_API_KEY", "paid-gemini-key")
    monkeypatch.setenv("GOOGLE_API_KEY", "paid-google-key")

    _request(q, "r1", "reading:0001:0")
    _request(q, "t1", "thesis:DECK")
    assert agent.answer_queue(echo=lambda s: None) == 2
    calls = (tmp_path / "agy_calls.txt").read_text(encoding="utf-8").splitlines()
    assert calls == [
        "gemini-4-hydrogen-medium gemini=- google=-",
        "gemini-4-neon-medium gemini=- google=-",
    ]
    assert agent.unanswered() == []
