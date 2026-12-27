from importlib.metadata import entry_points

from ..config import get_settings
from ..errors import NotFound, Unsupported
from .base import Model, ProviderAdapter
from .bfl import BFLAdapter
from .fixture import FixtureAdapter
from .gemini import GeminiAdapter
from .openai import OpenAIAdapter


def adapters() -> dict[str, ProviderAdapter]:
    """Built-in adapters plus any installed package that registers the "lumenos.providers" entry point.

    Installing a Python package is the permission step: nothing is downloaded or loaded from the web app.
    """
    found: list[ProviderAdapter] = [OpenAIAdapter(), GeminiAdapter(), BFLAdapter()]
    if get_settings().enable_fixtures:
        found.append(FixtureAdapter())
    found += [entry.load()() for entry in entry_points(group="lumenos.providers")]
    return {a.id: a for a in found}


def all_models() -> list[Model]:
    return [m for a in adapters().values() for m in a.models()]


def get_model(provider: str, model_id: str) -> tuple[ProviderAdapter, Model]:
    adapter = adapters().get(provider)
    if adapter:
        for model in adapter.models():
            if model.id == model_id:
                return adapter, model
    raise NotFound(f"No model {provider}/{model_id} is registered.")


def clean_params(model: Model, params: dict, references: int) -> dict:
    """Validate against the model's declared capabilities. Unsupported settings are refused, never dropped."""
    given = {k: v for k, v in params.items() if v is not None}
    ratio = given.pop("aspect_ratio", None) or model.aspect_ratios[0]
    count = given.pop("count", 1)
    if ratio not in model.aspect_ratios:
        raise Unsupported(f"{model.name} does not support {ratio}. It supports {', '.join(model.aspect_ratios)}.")
    if type(count) is not int or not 1 <= count <= model.max_outputs:
        raise Unsupported(f"{model.name} returns between 1 and {model.max_outputs} images per request.")
    if references > model.max_references:
        raise Unsupported(f"{model.name} accepts at most {model.max_references} reference images here.")
    clean = {"aspect_ratio": ratio, "count": count}
    for name in given.keys() - model.params.keys():
        raise Unsupported(f"{model.name} has no {name.replace('_', ' ')} setting.")
    for name, spec in model.params.items():
        value = given.get(name, spec["default"])
        if value is None:
            clean[name] = None
        elif spec["type"] == "choice":
            if value not in spec["options"]:
                raise Unsupported(f"{name.replace('_', ' ').capitalize()} must be one of {', '.join(spec['options'])}.")
            clean[name] = value
        else:
            if type(value) is not int or not spec["min"] <= value <= spec["max"]:
                raise Unsupported(f"{name.capitalize()} must be a whole number from {spec['min']} to {spec['max']}.")
            clean[name] = value
    return clean
