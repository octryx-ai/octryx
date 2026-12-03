"""Compare today's detectors with Presidio on the frozen PII sample: quality, latency, memory (see README.md)."""

from __future__ import annotations

import argparse
import json
import platform
import resource
import statistics
import sys
import time
from collections.abc import Callable
from importlib import metadata
from typing import Any

from app.services.content_detection.scanner import scan_text
from app.services.content_detection.vocabulary import CATEGORY_PII, DETECTOR_EMAIL, DETECTOR_IBAN, DETECTOR_PHONE

from .pii_sample import load_sample
from .pii_scoring import Scored, Span, score

TODAY_TYPES = {DETECTOR_EMAIL: "email", DETECTOR_PHONE: "phone", DETECTOR_IBAN: "iban"}
PRESIDIO_TYPES = {"PERSON": "person", "LOCATION": "location", "PHONE_NUMBER": "phone", "EMAIL_ADDRESS": "email",
                  "IBAN_CODE": "iban", "DATE_TIME": "date_of_birth"}
MODELS = {"de": "de_core_news_{size}", "en": "en_core_web_{size}"}
# Labels a spaCy model emits that are not personal data; ORG is left out as Presidio's own default does.
_IGNORED_LABELS = ["ORG", "ORGANIZATION", "MISC", "NORP", "CARDINAL", "EVENT", "LANGUAGE", "LAW", "MONEY", "ORDINAL",
                   "PERCENT", "PRODUCT", "QUANTITY", "WORK_OF_ART"]
LONG_TEXT_REPEAT = 5
# spaCy initialises lazily on its first texts; without a warm-up the first configuration's latency is inflated.
WARM_UP_TEXTS = 10

Raw = list[tuple[Span, float]]


def today_spans(text: str) -> list[Span]:
    report = scan_text(text, "eval")
    return [Span(TODAY_TYPES.get(item.detector, item.detector), item.start, item.end)
            for item in report.all_findings() if item.category == CATEGORY_PII]


def presidio_engine(size: str) -> Any:
    try:
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.nlp_engine import NlpEngineProvider
    except ImportError as error:
        message = f"presidio-analyzer is not importable ({error}); put its site directory on PYTHONPATH"
        raise SystemExit(message) from None
    config = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": lang, "model_name": name.format(size=size)} for lang, name in MODELS.items()],
        "ner_model_configuration": {
            "model_to_presidio_entity_mapping": {"PER": "PERSON", "PERSON": "PERSON", "LOC": "LOCATION",
                                                 "GPE": "LOCATION", "FAC": "LOCATION", "DATE": "DATE_TIME",
                                                 "TIME": "DATE_TIME"},
            "labels_to_ignore": _IGNORED_LABELS,
        },
    }
    nlp = NlpEngineProvider(nlp_configuration=config).create_engine()
    registry = RecognizerRegistry(supported_languages=list(MODELS))
    registry.load_predefined_recognizers(languages=list(MODELS), nlp_engine=nlp)
    return AnalyzerEngine(nlp_engine=nlp, registry=registry, supported_languages=list(MODELS))


def presidio_raw(engine: Any, text: str, languages: tuple[str, ...]) -> Raw:
    found: Raw = []
    for lang in languages:
        for result in engine.analyze(text, language=lang, entities=list(PRESIDIO_TYPES)):
            found.append((Span(PRESIDIO_TYPES[result.entity_type], result.start, result.end), result.score))
    return found


def _rss_mb() -> float:
    # ru_maxrss is bytes on macOS and kilobytes on Linux.
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


def _timed(run: Callable[[dict[str, Any]], Any], texts: list[dict[str, Any]]) -> tuple[list[Any], dict[str, float]]:
    results, millis = [], []
    for item in texts:
        started = time.perf_counter()
        results.append(run(item))
        millis.append((time.perf_counter() - started) * 1000)
    kilobytes = sum(len(item["text"].encode()) for item in texts) / 1024
    ordered = sorted(millis)
    return results, {"ms_per_kb": round(sum(millis) / kilobytes, 2), "p50_ms": round(statistics.median(millis), 2),
                     "p95_ms": round(ordered[int(0.95 * (len(ordered) - 1))], 2)}


def _scored(texts: list[dict[str, Any]], predicted: list[list[Span]]) -> dict[str, object]:
    return score(Scored(tuple(Span(**gold) for gold in item["spans"]), tuple(spans), item["lang"])
                 for item, spans in zip(texts, predicted, strict=True))


def _above(raw: list[Raw], threshold: float) -> list[list[Span]]:
    return [[span for span, value in found if value >= threshold] for found in raw]


def _presidio_configs(engine: Any, size: str, texts: list[dict[str, Any]], today: list[list[Span]],
                      thresholds: list[float]) -> dict[str, Any]:
    configs: dict[str, Any] = {}
    for mode in ("sample_language", "bilingual"):
        def analyze(item: dict[str, Any], mode: str = mode) -> Raw:
            languages = (item["lang"],) if mode == "sample_language" else tuple(MODELS)
            return presidio_raw(engine, item["text"], languages)

        raw, latency = _timed(analyze, texts)
        for threshold in thresholds:
            alone = _above(raw, threshold)
            both = [first + second for first, second in zip(today, alone, strict=True)]
            key = f"{size}:{mode}:{threshold}"
            configs[f"presidio:{key}"] = {"latency": latency, "scores": _scored(texts, alone)}
            configs[f"today+presidio:{key}"] = {"scores": _scored(texts, both)}
            # A date is not a date of birth: this variant shows what the other entity types cost and find alone.
            undated = [[span for span in found if span.type != "date_of_birth"] for found in both]
            configs[f"today+presidio_without_dates:{key}"] = {"scores": _scored(texts, undated)}
    return configs


def _long_text(texts: list[dict[str, Any]], engines: dict[str, Any]) -> dict[str, Any]:
    long = "\n\n".join(item["text"] for item in texts) * LONG_TEXT_REPEAT
    report: dict[str, Any] = {"chars": len(long)}
    started = time.perf_counter()
    today_spans(long)
    report["today_ms"] = round((time.perf_counter() - started) * 1000, 1)
    for size, engine in engines.items():
        for languages in (("de",), tuple(MODELS)):
            started = time.perf_counter()
            presidio_raw(engine, long, languages)
            report[f"presidio:{size}:{'+'.join(languages)}_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return report


def run(sizes: list[str], thresholds: list[float]) -> dict[str, Any]:
    texts = load_sample()["texts"]
    today, today_latency = _timed(lambda item: today_spans(item["text"]), texts)
    report: dict[str, Any] = {
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "rss_mb_before_models": _rss_mb()},
        "sample": {"texts": len(texts), "labelled_spans": sum(len(item["spans"]) for item in texts)},
        "configs": {"today": {"latency": today_latency, "scores": _scored(texts, today)}},
        "engines": {},
    }
    engines: dict[str, Any] = {}
    for size in sizes:
        before, started = _rss_mb(), time.perf_counter()
        engines[size] = presidio_engine(size)
        load_s = round(time.perf_counter() - started, 2)
        for item in texts[:WARM_UP_TEXTS] + texts[-WARM_UP_TEXTS:]:
            presidio_raw(engines[size], item["text"], tuple(MODELS))
        report["engines"][size] = {"load_s": load_s, "peak_rss_mb_added": round(_rss_mb() - before, 1),
                                   "models": [name.format(size=size) for name in MODELS.values()]}
        report["configs"].update(_presidio_configs(engines[size], size, texts, today, thresholds))
    report["environment"]["versions"] = {name: metadata.version(name) for name in ("presidio-analyzer", "spacy")}
    report["long_text"] = _long_text(texts, engines)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default="md,lg")
    parser.add_argument("--thresholds", default="0.3,0.5,0.7")
    args = parser.parse_args(argv)
    sizes = [size for size in args.sizes.split(",") if size]
    report = run(sizes, [float(value) for value in args.thresholds.split(",")])
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
