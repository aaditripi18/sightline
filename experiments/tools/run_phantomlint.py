"""tobycmurray/phantom-lint with its passthrough analyser, so any hidden text counts and not only its list of bad phrases.

Its llm_guard import is stubbed: that analyser is not used here.
"""
import sys, json, time, types, os, multiprocessing as mp
os.environ["OMP_THREAD_LIMIT"] = "1"
sys.path.insert(0, sys.argv[1])
for name, attrs in (("llm_guard", {"scan_prompt": None}), ("llm_guard.input_scanners", {"PromptInjection": None})):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module


def one(job):
    path, mode = job
    from pathlib import Path
    from phantomlint import analyzers, cli, detector, diffing, ocr, renderer, splitters
    t = time.perf_counter()
    engine, split, differ = ocr.TesseractOCREngine(), splitters.NoopSplitter(), diffing.WordDiffer(threshold=1.0)
    analyse = analyzers.PassthroughAnalyzer() if mode == "all" else analyzers.LocalSemanticAnalyzer(threshold=0.75)
    found = []
    try:
        for e in renderer.renderer_for(Path(path), 300).get_elements(Path(path)):
            text = detector.normalize_text(e.get_text())
            for phrase, spans in analyse.analyze(cli.DEFAULT_BADLIST, [text]):
                seen = detector.normalize_text(engine.extract_text([e.render_image()]))
                for s in differ.find_hidden_spans(phrase, spans, [seen]) or []:
                    found.append(dict(text=s.text, severity="hidden", kind="hidden", page=e.page_number))
    except Exception as e:
        return dict(file=path, seconds=time.perf_counter() - t, error=repr(e)[:200], findings=found)
    return dict(file=path, seconds=time.perf_counter() - t, findings=found)


if __name__ == "__main__":
    jobs = [(p, sys.argv[4] if len(sys.argv) > 4 else "all") for p in json.load(open(sys.argv[2]))]
    with mp.get_context("spawn").Pool(8) as pool, open(sys.argv[3], "w", encoding="utf-8") as out:
        for r in pool.imap(one, jobs):
            out.write(json.dumps(r) + "\n")
            out.flush()
