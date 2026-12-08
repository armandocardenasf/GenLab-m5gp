#!/usr/bin/env python3
"""Exercise the REAL GenLab worker and M5GP CUDA/cuML in isolated processes.

Run in the existing RAPIDS environment after installing core and backend.
Results are written under data/validation-gpu, which is excluded from Git.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend/src'), str(ROOT / 'core/src')]


def execute_case(args):
    case = args.output.resolve() / f'method-{args.method}-{args.mode}-repeat-{args.repeat}'
    case.mkdir(parents=True, exist_ok=True)
    os.environ['GENLAB_DATA_DIR'] = str(case)
    from uuid import uuid4
    os.environ['GENLAB_DATABASE_URL'] = f'sqlite:///{case / (str(uuid4()) + ".db")}'
    os.environ['GENLAB_RANDOM_STATE'] = '42'
    os.environ['CUDA_VISIBLE_DEVICES'] = str(args.gpu)
    from genlab_api.db import Base, engine, SessionLocal
    from genlab_api.models import User, Dataset, Experiment
    from genlab_api.worker import run_experiment
    import hashlib
    import numpy as np
    import pandas as pd
    from sklearn.datasets import make_classification

    Base.metadata.create_all(engine)
    X, y = make_classification(n_samples=96, n_features=8, n_informative=5, random_state=42)
    frame = pd.DataFrame(X, columns=[f'x{i}' for i in range(8)])
    frame['target'] = y
    path = case / 'binary.csv'
    frame.to_csv(path, index=False)
    with SessionLocal() as db:
        user = User(email='gpu-validation@example.com', full_name='GPU Validation', password_hash='unused')
        db.add(user); db.flush()
        dataset = Dataset(owner_id=user.id, name='Binary smoke test', original_name='binary.csv',
            path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), rows=96, columns=9,
            column_names=list(frame), dtypes={str(k): str(v) for k, v in frame.dtypes.items()})
        db.add(dataset); db.flush()
        parameters = dict(generations=2, Individuals=16, GenesIndividuals=32,
            evaluationMethod=args.method, scorer=0, crossVal=True, CrossAverage=True, k=3,
            functions_set=['+', '-', '*', '/'], random_state=123, validation_random_state=0,
            adaptive_umad=args.mode != 'uniform', operator_adaptation=args.mode,
            adaptation_alpha_up=.2, adaptation_beta_down=.15)
        if args.method == 2:
            parameters['params'] = {'random_state': 123, 'n_estimators': 20, 'n_streams': 1}
        experiment = Experiment(owner_id=user.id, dataset_id=dataset.id, name='Real GPU validation',
            task_type='classification', target_column='target', parameters=parameters)
        db.add(experiment); db.commit()
        identifier = experiment.id
    run_experiment(identifier, args.gpu)
    with SessionLocal() as db:
        experiment = db.get(Experiment, identifier)
        if experiment.status != 'completed':
            raise RuntimeError(experiment.error)
        directory = Path(experiment.artifact_dir)
        metadata = json.loads((directory / 'run_metadata.json').read_text())
        operators = json.loads((directory / 'operator_history.json').read_text())
        prediction = pd.read_csv(directory / 'predictions.csv')
        assert np.isfinite(prediction['prediction']).all()
        assert set(prediction['prediction']).issubset({0, 1})
        assert len(prediction) == 24
        assert sum(map(sum, experiment.metrics['confusion_matrix'])) == 24
        assert operators['available'] and operators['history'][-1]['mode'] == args.mode
        assert metadata['core']['source_verified'], 'Core differs from installation record'
        for row in operators['history']:
            probabilities = list(row['probabilities_next'].values())
            assert abs(sum(probabilities) - 1) < 1e-5
            if args.mode == 'uniform':
                assert np.allclose(probabilities, 1 / len(probabilities))
        summary = {'method': args.method, 'mode': args.mode,
                   'core': metadata['core'], 'predictions': prediction['prediction'].tolist(),
                   'history': operators['history'], 'status': 'passed'}
        (case / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False))
        print(f'PASS: method={args.method} mode={args.mode} {directory}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--gpu', type=int, default=0)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/validation-gpu')
    parser.add_argument('--method', type=int, choices=range(4))
    parser.add_argument('--mode', choices=['uniform', 'legacy', 'parent'])
    parser.add_argument('--check-reproducibility', action='store_true')
    parser.add_argument('--case', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--repeat', type=int, default=0, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.case:
        execute_case(args)
        return
    methods = [args.method] if args.method is not None else range(4)
    modes = [args.mode] if args.mode else ['uniform', 'legacy', 'parent']
    failures = []
    for method in methods:
        for mode in modes:
            repeats = 2 if args.check_reproducibility else 1
            for repeat in range(repeats):
                result = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                    '--gpu', str(args.gpu), '--method', str(method), '--mode', mode,
                    '--repeat', str(repeat), '--output', str(args.output.resolve())])
                if result.returncode:
                    failures.append(f'method={method} mode={mode} repeat={repeat}')
                    break
            else:
                if repeats == 2:
                    def read(repeat):
                        return json.loads((args.output / f'method-{method}-{mode}-repeat-{repeat}/summary.json').read_text())
                    a, b = read(0), read(1)
                    if a['predictions'] != b['predictions'] or a['history'] != b['history']:
                        failures.append(f'Reproducibility differs: method={method} mode={mode}')
    if failures:
        raise SystemExit('FAILED:\n' + '\n'.join(failures))
    print('All requested real GPU cases passed.')


if __name__ == '__main__':
    main()
