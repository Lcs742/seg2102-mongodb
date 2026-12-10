"""Summarise the saved database measurements and draw the two-size comparison."""
import csv
import json
from pathlib import Path
from statistics import mean, median, stdev
from collections import defaultdict, Counter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

base = Path(__file__).resolve().parent
archive = base.parent/"recorded_runs"
results = archive if archive.is_dir() else base.parent/"experiment"/"results"
layouts = {"embedded":"E","referenced":"R","hybrid_5":"H5","hybrid_20":"H20","hybrid_100":"H100"}
profile_names = {"read_heavy":"Read-heavy","balanced":"Balanced","write_heavy":"Write-heavy"}
def read(path):
    return json.loads(path.read_text(encoding="utf-8"))
def write_csv(name, rows):
    with (base/name).open("w", newline="",encoding="utf-8") as output:
        writer=csv.DictWriter(output,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
def average_runs(rows):
    means=[r["mean_ms"] for r in rows]
    return {"runs":len(rows),"timed":sum(r["n"] for r in rows),
        "mean_ms":mean(means), "sd_run_means_ms":stdev(means),
        "min_run_mean_ms":min(means),"max_run_mean_ms":max(means),
        "median_run_medians_ms":median(r["median_ms"] for r in rows),
        "median_run_p95_ms":median(r["p95_ms"] for r in rows)}
def main():
    selector=read(results/"selection_evaluation.json")
    frozen=read(results/"frozen_selection.json")
    assert selector["status"]=="evaluated_on_actual_holdout_sequences"
    byphase={}
    rows_all=[]; storage=[]; checks=[]; raw_counts={}
    for phase in ("pilot","calibration","evaluation"):
        candidates=[p for p in results.glob("*_"+phase) if read(p/"metadata.json")["status"]=="complete"]
        if len(candidates)!=1: raise ValueError(f"Expected 1 completed {phase} directory, found {len(candidates)}")
        directory=candidates[0]
        meta=read(directory/"metadata.json")
        rows=read(directory/"summary.json")
        expect=len(meta["dataset_sizes"])*meta["runs"]*5*7*meta["samples_per_case"]
        raw=Counter()
        with (directory/"samples.csv").open(newline="",encoding="utf-8") as handle:
            for r in csv.DictReader(handle):
                assert r["phase"]==phase and float(r["latency_ms"])>=0
                raw[(int(r["dataset_orders"]),int(r["run"]),r["model"],r["workload"])]+=1
        assert len(raw)==len(rows) and raw.total()==expect
        for r in rows:
            assert raw[(r["dataset_orders"],r["run"],r["model"],r["workload"])]==r["n"]==meta["samples_per_case"]
        raw_counts[phase]=expect
        for size in meta["dataset_sizes"]:
            vr=read(directory/f"validation_{size}.json")
            assert all(r["passed"] for r in vr)
            checks.append({"phase":phase,"orders":size,"passed":len(vr),"failed":0})
        grouped=defaultdict(list)
        for r in rows:
            grouped[(r["dataset_orders"],r["model"],r["workload"],"all")].append(r)
            if r["workload"] in profile_names:
                for op, sample in r["per_operation"].items():
                    grouped[(r["dataset_orders"],r["model"],r["workload"],op)].append(sample)
        for (size,model,workload,op), grp in grouped.items():
            rows_all.append({"phase":phase,"orders":size,"layout":layouts[model],"workload":workload,"operation":op,**average_runs(grp)})
        sg=defaultdict(list)
        for r in read(directory/"storage.json"):
            sg[(r["dataset_orders"],r["model"])].append(r)
        for (size,m), grp in sg.items():
            row={"phase":phase,"orders":size,"layout":layouts[m]}
            for k in ("logical_data_bytes","allocated_collection_bytes","index_bytes"):
                vals=[r[k] for r in grp]
                row[k]=median(vals)
                row["min_"+k]=min(vals);row["max_"+k]=max(vals)
            storage.append(row)
        byphase[phase]={"dir":directory.name,"seed":meta["seed"],"mongodb":meta["mongodb"]}
    write_csv("latency_by_operation.csv",rows_all)
    write_csv("storage_bytes.csv",storage)
    write_csv("validation_counts.csv",checks)
    choices=[]
    for val in selector["results"]:
        size,profile=val["dataset_orders"],val["profile"]
        measures=val["candidate_measurements"]
        h20=measures["hybrid_20"]["mean_of_run_means_ms"]
        for label, method in val["methods"].items():
            obs=method["observed"]
            chosen=obs["mean_of_run_means_ms"]
            choice={"orders":size,"profile":profile,"method":label,"chosen":layouts[method["selected"]],
                "chosen_ms":chosen,"H20_ms":h20,"change_vs_H20_percent":100*(chosen/h20-1),
                "best":layouts[val["hindsight_best_observed_candidate"]],"gap_percent":method["empirical_candidate_gap_percent"],
                "reads_over_frozen_limits":",".join(method["violations_of_frozen_calibration_limits"]),
                "reads_over_relative_H20":",".join(method["holdout_relative_H20_tolerance_violations"])}
            choices.append(choice)
    write_csv("holdout_choices.csv",choices)
    evaluated_rows=read(results/byphase["evaluation"]["dir"]/"summary.json")
    means={(r["dataset_orders"],r["workload"],layouts[r["model"]],r["run"]):r["mean_ms"] for r in evaluated_rows}
    pairs=[]
    for choice in choices:
        for repeat in range(1,6):
            case=(choice["orders"],choice["profile"])
            baseline=means[(*case,"H20",repeat)]
            candidate=means[(*case,choice["chosen"],repeat)]
            pairs.append({"orders":choice["orders"],"profile":choice["profile"],"method":choice["method"],
                "choice":choice["chosen"],"repeat":repeat,"mean_ms":candidate,"H20_mean_ms":baseline,
                "difference_ms":candidate-baseline,"change_percent":100*(candidate/baseline-1)})
    write_csv("matched_repetitions.csv",pairs)
    assert frozen["calibration_seed"]==byphase["calibration"]["seed"]!=byphase["evaluation"]["seed"]
    summary={"raw_sample_counts":raw_counts,"validation":checks,"phases":byphase,"choices":choices}
    (base/"report_numbers.json").write_text(json.dumps(summary,indent=2)+"\n")
    plot(rows_all)
    print("Verified raw sample counts:",raw_counts)

def plot(rows):
    selected=[r for r in rows if r["phase"]=="evaluation" and r["workload"]=="balanced" and r["operation"]=="all"]
    fig,ax=plt.subplots(figsize=(3.45,2.13))
    names=list(layouts.values())
    for n, offset, marker, color in ((1000,.14,"o","#135c82"),(10000,-.14,"D","#9b4a1e")):
        chosen={v["layout"]:v for v in selected if v["orders"]==n}
        x=[chosen[label]["mean_ms"] for label in names]
        left=[v-chosen[label]["min_run_mean_ms"] for v,label in zip(x,names)]
        right=[chosen[label]["max_run_mean_ms"]-v for v,label in zip(x,names)]
        ax.errorbar(x,[i+offset for i in range(len(names))],xerr=[left,right],
            ms=3.8,fmt=marker,color=color,lw=.85,capsize=2,label=f"{n:,} orders")
    ax.set_yticks(range(len(names)),names)
    ax.invert_yaxis()
    ax.set_xlabel("Mean response time (ms)",fontsize=8)
    ax.tick_params(labelsize=8,length=2)
    ax.grid(axis="x",color="#dedede",linewidth=.6)
    ax.spines[["top","right"]].set_visible(False)
    ax.legend(loc="upper center",bbox_to_anchor=(.53,1.22),ncol=2,fontsize=7,frameon=False,
              handlelength=1.4,columnspacing=1.0,handletextpad=.3)
    ax.set_xlim(left=0)
    fig.subplots_adjust(left=.12,right=.98,bottom=.23,top=.82)
    fig.savefig(base/"balanced_workload.png",dpi=350,bbox_inches="tight",pad_inches=.025)
    plt.close(fig)
if __name__=="__main__":
    main()
