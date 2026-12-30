"""Logs an evaluation run to MLflow (experiment expense-tracker-evaluation). Without a tracking address nothing is sent.
Only numbers, ids and error kinds go there: what was bought stays in the database."""
import math
import re

from . import metrics

EXPERIMENT = 'expense-tracker-evaluation'


def _key(*parts) -> str:
    return re.sub(r'[^A-Za-z0-9_\-. /]', '_', '.'.join(str(p) for p in parts))


def flat_metrics(report: dict) -> dict[str, float]:
    out = {}
    for task, part in report['tasks'].items():
        out[_key(task, 'cases')] = part['cases']
        for split, body in part['splits'].items():
            for name, agg in body['runs'].items():
                out[_key(task, split, name)] = agg['mean']
                out[_key(task, split, name, 'sd')] = agg['sd']
            out[_key(task, split, 'flip_rate')] = body['flip_rate']
            first = body['first_run']
            for name, v in first.items():
                if isinstance(v, dict) and 'low' in v:
                    out[_key(task, split, name, 'low')], out[_key(task, split, name, 'high')] = v['low'], v['high']
            if 'leaf_interval' in body:
                out[_key(task, split, 'leaf_low')], out[_key(task, split, 'leaf_high')] = body['leaf_interval']['low'], body['leaf_interval']['high']
    return {k: float(v) for k, v in out.items() if v is not None and not math.isnan(float(v))}


def compare(report: dict, baseline: dict) -> dict[str, float]:
    """Paired difference to a baseline run on the items both scored: change with its interval, and McNemar's p."""
    out = {}
    for task, now in report['predictions'].items():
        before = baseline.get(task, {})
        keys = sorted(set(now) & set(before))
        if not keys:
            continue
        a = [before[k][0] == before[k][1] for k in keys]
        b = [now[k][0] == now[k][1] for k in keys]
        diff, low, high = metrics.paired_bootstrap(a, b)
        out.update({_key('vs_baseline', task, 'accuracy_diff'): diff, _key('vs_baseline', task, 'diff_low'): low,
                    _key('vs_baseline', task, 'diff_high'): high, _key('vs_baseline', task, 'mcnemar_p'): metrics.mcnemar(a, b),
                    _key('vs_baseline', task, 'verdict'): metrics.verdict(diff),
                    _key('vs_baseline', task, 'n'): len(keys)})
    return {k: float(v) for k, v in out.items()}


def log_report(settings, report: dict, params: dict, tag_baseline: bool = False, baseline_run: str | None = None) -> str | None:
    if not settings.mlflow_tracking_uri:
        return None
    import mlflow
    from mlflow import MlflowClient
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_experiment(EXPERIMENT)
    client = MlflowClient()
    if baseline_run is None:
        experiment = client.get_experiment_by_name(EXPERIMENT)
        tagged = client.search_runs([experiment.experiment_id], "tags.baseline = 'true'", order_by=['start_time DESC'], max_results=1)
        baseline_run = tagged[0].info.run_id if tagged else None
    with mlflow.start_run(run_name=f"{params['git_sha']}-{params['prompt_hash']}") as run:
        mlflow.log_params(params)
        mlflow.set_tags({'baseline': 'true' if tag_baseline else 'false'})
        mlflow.log_metrics(flat_metrics(report))
        if baseline_run:
            mlflow.log_metrics(compare(report, mlflow.artifacts.load_dict(f'runs:/{baseline_run}/predictions.json')))
            mlflow.set_tag('baseline_run', baseline_run)
        mlflow.log_dict(report['predictions'], 'predictions.json')
        mlflow.log_dict(report['problems'], 'problems.json')
        return run.info.run_id
