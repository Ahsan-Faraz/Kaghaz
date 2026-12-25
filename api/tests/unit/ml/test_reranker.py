import pytest
import torch

from kaghaz.ml.reranker import shrink

pytestmark = pytest.mark.unit


def _network() -> torch.nn.Sequential:
    torch.manual_seed(7)
    return torch.nn.Sequential(torch.nn.Linear(64, 32), torch.nn.ReLU(), torch.nn.Linear(32, 1))


def test_shrunk_model_gives_nearly_the_same_scores() -> None:
    model = _network()
    given = torch.rand(20, 64)
    before = model(given).detach()

    assert shrink(model)

    after = model(given).detach()
    assert not isinstance(model[0], torch.nn.Linear)
    assert not torch.equal(before, after)
    assert torch.allclose(before, after, atol=0.05)


def test_model_is_left_alone_where_8_bit_layers_cannot_run(monkeypatch) -> None:
    monkeypatch.setattr("kaghaz.ml.reranker._ENGINE", "not-in-this-build")
    model = _network()

    assert not shrink(model)
    assert isinstance(model[0], torch.nn.Linear)
