"""CPU integration checks. Estimator doubles do NOT validate CUDA execution."""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sklearn.base import BaseEstimator
from sklearn.datasets import make_classification, make_regression
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.neighbors import KNeighborsClassifier
from sklearn.svm import SVC
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from genlab_api import db as database, worker
from genlab_api.models import Dataset, Experiment, User
from genlab_api.routers.experiments import operator_history, run_metadata, artifact
from genlab_api.schemas import ExperimentCreate
from genlab_api.services import gpu, operator_adaptation


class ClassifierDouble(BaseEstimator):
    def __init__(self, generations=2, Individuals=8, GenesIndividuals=16,
                 evaluationMethod=0, scorer=0, crossVal=True, k=3,
                 averageMode='macro', CrossAverage=False, params=None,
                 validation_random_state=0, random_state=None,
                 adaptive_umad=True, operator_adaptation='legacy',
                 adaptation_rate=.08, adaptation_alpha_up=None,
                 adaptation_beta_down=None, operator_epsilon=.02,
                 operator_temperature=1., logPath='log/'):
        for key, value in locals().copy().items():
            if key != 'self':
                setattr(self, key, value)

    def fit(self, X, y):
        options = [LogisticRegression(), SVC(),
                   RandomForestClassifier(n_estimators=5, random_state=self.random_state),
                   KNeighborsClassifier(n_neighbors=3)]
        self.estimator_ = options[min(self.evaluationMethod, 3)].fit(X, y)
        mode = self.operator_adaptation if self.adaptive_umad else 'uniform'
        self.operator_history_ = [{
            'generation': 0, 'mode': mode, 'probabilities_next': {-1: .5, -2: .5}
        }, {'generation': 1, 'mode': mode, 'probabilities_next': {-1: .5, -2: .5},
            'credit': {-1: .02}, 'exposures': {-1: 1}}]
        self.initial_fitness_, self.final_fitness_ = .7, .8
        self.evolution_seeds_ = [self.random_state]
        print('Initial Index: 0  Initial Fit: 0.7')
        print('Generation: 1  Train Fit: 0.8')
        return self

    def predict(self, X):
        return self.estimator_.predict(X)

    def get_model(self):
        return 'test estimator, not GPU M5GP'

    def complexity(self):
        return 3


class RegressorDouble(ClassifierDouble):
    def fit(self, X, y):
        super().fit(X, (y > np.median(y)).astype(int))
        self.estimator_ = Ridge().fit(X, y)
        return self


@pytest.mark.parametrize('task', ['classification', 'regression'])
@pytest.mark.parametrize('parameters', [
    {'adaptive_umad': 'false'}, {'operator_adaptation': 'unknown'},
    {'adaptation_alpha_up': -.1}, {'adaptation_beta_down': 1.1},
    {'adaptation_rate': float('nan')}, {'operator_temperature': 0},
    {'operator_epsilon': 2}, {'random_state': True}, {'random_state': -1},
    {'validation_random_state': 1.5},
])
def test_api_rejects_invalid_operator_parameters(task, parameters):
    with pytest.raises(ValidationError):
        ExperimentCreate(name='Invalid', dataset_id='ds', task_type=task,
                         target_column='y', parameters=parameters)


def test_old_core_is_rejected_instead_of_ignoring_umad():
    class Old:
        def __init__(self, generations=2):
            pass
    with pytest.raises(ValueError, match='Core M5GP incompatible'):
        operator_adaptation.require_updated_core(Old)


def test_json_arrays_and_seed_none_are_preserved():
    assert worker._json_value(np.array([1, 2])) == [1, 2]
    assert worker._json_value(np.float64('nan')) is None
    assert operator_adaptation.validate_operator_parameters({'random_state': None}, 'classification')['random_state'] is None
    assert 'random_state' not in operator_adaptation.validate_operator_parameters({}, 'classification')


@pytest.mark.parametrize('method', range(4))
@pytest.mark.parametrize('mode', ['uniform', 'legacy', 'parent'])
def test_classification_worker_end_to_end_cpu_double(tmp_path, monkeypatch, method, mode):
    _exercise_worker(tmp_path, monkeypatch, 'classification', method, mode)


@pytest.mark.parametrize('mode', ['uniform', 'legacy', 'parent'])
def test_regression_worker_end_to_end_cpu_double(tmp_path, monkeypatch, mode):
    _exercise_worker(tmp_path, monkeypatch, 'regression', 4, mode)


def _exercise_worker(tmp_path, monkeypatch, task, method, mode, split=None):
    import m5gp
    monkeypatch.setattr(operator_adaptation, 'ensure_gpu_runtime', lambda: None)
    import genlab_api.config as config
    monkeypatch.setitem(m5gp.__dict__, 'm5gpClassifier', ClassifierDouble)
    monkeypatch.setitem(m5gp.__dict__, 'm5gpRegressor', RegressorDouble)
    monkeypatch.setattr(operator_adaptation, 'core_provenance', lambda cls: {
        'commit': 'test-double', 'source_verified': False,
    })
    settings = SimpleNamespace(
        artifact_dir=tmp_path / 'artifacts', log_dir=tmp_path / 'logs',
        random_state=42, test_size=.25, app_version='1.1.0',
    )
    monkeypatch.setattr(config, 'get_settings', lambda: settings)
    engine = create_engine(f'sqlite:///{tmp_path / "test.db"}', connect_args={'check_same_thread': False})
    database.Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(database, 'SessionLocal', Session)
    monkeypatch.setattr(gpu, 'release', lambda *args: None)
    db = Session()
    X, y = (make_classification(n_samples=80, n_features=8, random_state=10)
            if task == 'classification' else make_regression(n_samples=80, n_features=8, random_state=10))
    path = tmp_path / 'dataset.csv'
    frame = pd.DataFrame(X, columns=[f'x{i}' for i in range(8)])
    frame['y'] = y
    frame.to_csv(path, index=False)
    user = User(email='test@example.com', full_name='Test User', password_hash='unused')
    db.add(user); db.flush()
    dataset = Dataset(owner_id=user.id, name='Test', original_name='dataset.csv', path=str(path),
                      sha256='0' * 64, rows=80, columns=9, column_names=list(frame), dtypes={})
    db.add(dataset); db.flush()
    params = ExperimentCreate(name='UMAD run', dataset_id=dataset.id, task_type=task, target_column='y',
        parameters={'evaluationMethod': method, 'adaptive_umad': mode != 'uniform',
                    'operator_adaptation': mode, 'adaptation_alpha_up': .2,
                    'adaptation_beta_down': .15, 'random_state': None if mode == 'uniform' else 123}).parameters
    exp = Experiment(owner_id=user.id, dataset_id=dataset.id, name='UMAD run', task_type=task,
                     target_column='y', parameters=params)
    exp.parameters = {**exp.parameters, '_genlab_split': split or {'random_state': 42}}
    db.add(exp); db.commit()
    worker.run_experiment(exp.id, 0)
    db.refresh(exp)
    assert exp.status == 'completed', exp.error
    directory = Path(exp.artifact_dir)
    result = json.loads((directory / 'experiment.json').read_text())
    metadata = json.loads((directory / 'run_metadata.json').read_text())
    operators = json.loads((directory / 'operator_history.json').read_text())
    assert operators['available']
    assert operators['history'][1]['mode'] == mode
    assert metadata['constructor_parameters']['adaptation_alpha_up'] == .2
    assert metadata['effective_parameters']['adaptation_beta_down'] == .15
    assert result['random_state'] == (None if mode == 'uniform' else 123)
    assert metadata['seeds']['external_split'] == 42
    indices = json.loads((directory / 'split_indices.json').read_text())
    assert len(indices['train']) == 60 and len(indices['test']) == 20
    assert not set(indices['train']) & set(indices['test'])
    if task == 'classification':
        assert sum(map(sum, exp.metrics['confusion_matrix'])) == 20
        assert (directory / 'classification_report.json').is_file()
    json.dumps(result, allow_nan=False)
    assert operator_history(exp)['available']
    assert run_metadata(exp)['schema_version'] == 2
    assert artifact('operator_history.json', exp).path == str(directory / 'operator_history.json') or Path(artifact('operator_history.json', exp).path) == directory / 'operator_history.json'
    if task == 'classification' and method == 0 and mode == 'parent':
        from fastapi.testclient import TestClient
        from genlab_api.main import app
        from genlab_api.security import current_user
        app.dependency_overrides[database.get_db] = lambda: db
        app.dependency_overrides[current_user] = lambda: user
        try:
            client = TestClient(app)
            base = f'/api/v1/experiments/{exp.id}'
            assert client.get(f'/api/v1/runs/{exp.id}/operator-history').json()['available']
            assert client.get(f'/api/v1/runs/{exp.id}/run-metadata').json()['schema_version'] == 2
            assert client.get(base + '/operator-history').json()['available']
            assert client.get(base + '/run-metadata').json()['schema_version'] == 2
            assert client.get(base + '/artifacts/operator_history.json').status_code == 200
            app.dependency_overrides[current_user] = lambda: SimpleNamespace(id='another-user')
            assert client.get(base + '/operator-history').status_code == 404
            assert client.get(base + '/run-metadata').status_code == 404
            assert client.get(f'/api/v1/runs/{exp.id}/operator-history').status_code == 404
        finally:
            app.dependency_overrides.clear()
    # Legacy executions retain a truthful empty response.
    (directory / 'operator_history.json').unlink()
    (directory / 'run_metadata.json').unlink()
    assert operator_history(exp)['available'] is False
    assert run_metadata(exp)['core'] is None
    db.close()
    return metadata, indices


def test_progress_decodes_native_r2(tmp_path, monkeypatch):
    import threading
    log = tmp_path / 'native.log'
    log.write_text('Initial Index: 0 Initial Fit: 5000.5\nGeneration: 1 Train Fit: 5000.75\n')
    records = []
    monkeypatch.setattr(worker, '_persist_progress', lambda identifier, progress: records.append(progress))
    stop = threading.Event()
    stop.set()
    worker._monitor_generation_progress('run', log, 1, stop, fitness_offset=5000)
    assert records[-1]['history'] == [{'generation': 0, 'fit': .5}, {'generation': 1, 'fit': .75}]


def test_provenance_detects_modified_core(tmp_path, monkeypatch):
    import hashlib
    source = tmp_path / 'm5gp.py'
    source.write_text('# installed core\n')
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    (tmp_path / 'SOURCE_INFO.json').write_text(json.dumps({
        'repository': 'https://github.com/armandocardenasf/m5gp-2.0.git',
        'commit': 'reviewed', 'files': {'m5gp.py': digest},
    }))
    monkeypatch.setattr(operator_adaptation.inspect, 'getfile', lambda cls: str(source))
    assert operator_adaptation.core_provenance(ClassifierDouble)['source_verified']
    source.write_text('# locally modified core\n')
    assert not operator_adaptation.core_provenance(ClassifierDouble)['source_verified']


def test_worker_preserves_predefined_external_kfold(tmp_path, monkeypatch):
    metadata, indices = _exercise_worker(tmp_path, monkeypatch, 'classification', 0, 'parent',
        {'strategy': 'kfold', 'random_state': 42, 'folds': 4, 'fold_index': 2, 'shuffle': True})
    assert metadata['split']['strategy'] == 'kfold'
    assert metadata['split']['fold_index'] == 2
    assert metadata['split']['actual_test_rows'] == len(indices['test']) == 20


@pytest.mark.parametrize('kind', ['group', 'preset'])
def test_group_and_preset_validate_umad(kind):
    from genlab_api.lab_schemas import ExperimentGroupCreate, ParameterPresetCreate
    cls = ExperimentGroupCreate if kind == 'group' else ParameterPresetCreate
    payload = dict(name='Configuration', task_type='classification', parameters={'operator_adaptation':'bad'})
    if kind == 'group':
        payload['datasets'] = [{'dataset_id': 'ds', 'target_column': 'y'}]
    with pytest.raises(ValidationError):
        cls(**payload)
    payload['parameters'] = {'adaptive_umad': False, 'operator_adaptation': 'parent'}
    assert cls(**payload).parameters['adaptive_umad'] is False
