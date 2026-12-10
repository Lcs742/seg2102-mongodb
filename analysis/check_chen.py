"""Check the separate Java experiment within a run and across runs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

def structure(text):
    """Read the printed six-collection format, retaining nesting, types, keys and duplicates."""
    blocks = re.split(r"(?=^Collection:)", text.strip(), flags=re.M)
    tokens = Counter()
    for block in filter(None, blocks):
        header = re.fullmatch(r"Collection:(\w+)\{(.*?)\}\s*keys:\{([^{}]*)\}", block.strip(), re.S)
        if not header:
            raise ValueError("Unrecognised collection format")
        name, fields, keys = header.groups()
        tokens[("collection", name, keys)] += 1
        path = [name]
        for line in fields.splitlines():
            part = line.strip()
            if not part:
                continue
            if part == "};":
                if len(path) == 1:
                    raise ValueError("Unbalanced schema")
                path.pop()
                continue
            for match in re.finditer(r"(\w+):\{",part):
                path.append(match[1])
                tokens[("nested",*path)] += 1
            field = re.sub(r"^(?:\w+:\{)+", "", part)
            if field:
                if not re.fullmatch(r"\w+:[\w\[\]]+;",field):
                    raise ValueError("Unexpected field: " + field)
                tokens[("field",*path,field)] += 1
        if len(path) != 1:
            raise ValueError("Unclosed nested field")
    if sum(v for k,v in tokens.items() if k[0]=="collection") != 6:
        raise ValueError("Expected six collection definitions")
    return tokens

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Output from compare_author_workloads.py")
    folder = parser.parse_args().directory
    archive = Path(__file__).resolve().parents[1] / "chen_workload_comparison" / "observed"
    def load(path):
        return json.loads((path / "comparison.json").read_text(encoding="utf-8"))
    run, recorded = load(folder), load(archive)
    if run["commit"] != recorded["commit"] or not run["all_three_schema_texts_identical"]:
        raise SystemExit("Upstream commit or exact schema comparison across inputs differs")
    print("CHEN ET AL.    Online-store schema generation, section 5.2.2")
    print("Input        Collections   Plans   Model cost   Same as Basic   Error messages")
    same_archive_text = True
    texts = set()
    for key in ("basic", "update10x", "update100x"):
        row = run["workloads"][key]
        old = recorded["workloads"][key]
        def block(path):
            return (path / key / "collection-definitions.txt").read_text(encoding="utf8").strip()
        fresh, original = block(folder), block(archive)
        for data, text in [(row,fresh),(old,original)]:
            if hashlib.sha256(text.encode("utf8")).hexdigest() != data["schema_text_sha256"]:
                raise SystemExit(f"Output hash mismatch for {key}")
        texts.add(fresh)
        same_archive_text &= fresh == original
        def attributes(data):
            return {k:v for k,v in data.items() if k not in ("schema_text_sha256","collections")}
        if (attributes(row) != attributes(old) or sorted(row["collections"]) != sorted(old["collections"])
                or row["exit_code"] or not row["matches_basic_schema_text"]
                or structure(fresh) != structure(original)):
            raise SystemExit(f"Schema or recorded metrics differ for {key}")
        print(f"{key:<12}{len(row['collections']):>9}{len(row['query_plan_names']):>11}"
              f"{row['final_reported_model_cost']:>13.1f}{'yes':>15}{len(row['upstream_error_messages']):>16}")
    if len(texts) != 1:
        raise SystemExit("Schema text differs across the three inputs")
    print("Exact schema text across the three inputs agrees.")
    print("Exact schema text matches 4 December archive:", same_archive_text)
    print("PASS  Field types, nesting, keys, query names and model costs match the archive.")
    print("The generator logs the delivers diagnostic. See chen_workload_comparison/README.md.")

if __name__ == "__main__":
    main()
