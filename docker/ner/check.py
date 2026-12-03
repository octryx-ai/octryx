"""Build-time check: the named-entity stack loads both models and detects against the image's own numpy."""

from __future__ import annotations

import importlib.metadata
import sys

from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_analyzer.predefined_recognizers import SpacyRecognizer

MODELS = {"de": "de_core_news_md", "en": "en_core_web_md"}
SAMPLES = {"de": ("Kundin Anna Keller wohnt in Zürich.", {"Anna Keller", "Zürich"}),
           "en": ("Please call James Turner in Leeds.", {"James Turner", "Leeds"})}
LABELS = {"PER": "PERSON", "PERSON": "PERSON", "LOC": "LOCATION", "GPE": "LOCATION", "FAC": "LOCATION"}


def main() -> int:
    numpy = importlib.import_module("numpy")
    if not numpy.__file__.startswith(sys.prefix) or "/opt/octryx/ner/" in numpy.__file__:
        print(f"numpy must come from the main closure, got {numpy.__file__}", file=sys.stderr)
        return 1
    for lang, model in MODELS.items():
        config = {"nlp_engine_name": "spacy", "models": [{"lang_code": lang, "model_name": model}],
                  "ner_model_configuration": {"model_to_presidio_entity_mapping": LABELS}}
        registry = RecognizerRegistry(supported_languages=[lang])
        registry.add_recognizer(SpacyRecognizer(supported_language=lang, supported_entities=["PERSON", "LOCATION"]))
        engine = AnalyzerEngine(nlp_engine=NlpEngineProvider(nlp_configuration=config).create_engine(),
                                registry=registry, supported_languages=[lang])
        text, expected = SAMPLES[lang]
        found = {text[item.start:item.end] for item in engine.analyze(text, language=lang, score_threshold=0.5)}
        if not expected <= found:
            print(f"{model}: expected {sorted(expected)}, found {sorted(found)}", file=sys.stderr)
            return 1
    print(f"named-entity stack ok: numpy {numpy.__version__}, spacy {importlib.metadata.version('spacy')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
