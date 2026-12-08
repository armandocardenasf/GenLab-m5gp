import { LineChart } from './charts';
import { useI18n } from './i18n';

export type OperatorRecord = {
  generation: number; mode: string; cdf_for_generation?: number;
  probabilities_next: Record<string, number>;
  improved_children?: number; tied_children?: number; worse_children?: number;
  success_rate?: number | null; mean_gain?: number | null;
  median_fitness?: number | null; invalid_children?: number;
  unique_genotypes?: number; credit?: Record<string, number>;
  exposures?: Record<string, number>;
};
export type OperatorHistory = {
  available: boolean; history: OperatorRecord[]; operator_names?: Record<string, string>;
};
type Values = Record<string, number | string | boolean | null>;

export function OperatorControls({values, onChange, hideSeed = false}: {
  values: Values; hideSeed?: boolean; onChange: (key: string, value: number | string | boolean | null) => void;
}) {
  const {t} = useI18n();
  const active = Boolean(values.adaptive_umad);
  const mode = String(values.operator_adaptation);
  return <fieldset className="form-wide umad-controls">
    <legend>{t('umad.configuration')}</legend>
    <div className="grid-form">
      <label className="checkbox-label"><input type="checkbox" checked={active}
        onChange={e => onChange('adaptive_umad', e.target.checked)} />{t('umad.enabled')}</label>
      <label>{t('umad.mode')}<select value={mode} disabled={!active}
        onChange={e => onChange('operator_adaptation', e.target.value)}>
        <option value="legacy">legacy</option><option value="uniform">uniform</option>
        <option value="parent">parent</option>
      </select></label>
      {['adaptation_rate', 'adaptation_alpha_up', 'adaptation_beta_down',
        'operator_epsilon', 'operator_temperature', ...(hideSeed ? [] : ['random_state'])].map(key => {
        const optional = key === 'random_state' || key === 'adaptation_alpha_up' || key === 'adaptation_beta_down';
        const legacyOnly = key === 'adaptation_alpha_up' || key === 'adaptation_beta_down';
        return <label key={key}>{key}<input type="number" step={key === 'random_state' ? 1 : 'any'}
          min={key === 'operator_temperature' ? undefined : 0}
          max={['adaptation_rate', 'adaptation_beta_down', 'operator_epsilon'].includes(key) ? 1 : key === 'random_state' ? 4294967295 : undefined}
          required={!optional} value={values[key] === null ? '' : Number(values[key])}
          disabled={legacyOnly && (!active || mode !== 'legacy')}
          onChange={e => onChange(key, e.target.value === '' && optional ? null : Number(e.target.value))} />
          {optional && <small>{t(key === 'random_state' ? 'umad.seedHint' : 'umad.rateHint')}</small>}
        </label>;
      })}
    </div><p className="panel-description">{t('umad.modeHint')}</p>
  </fieldset>;
}

export function OperatorAnalysis({data}: {data: OperatorHistory | null}) {
  const {t} = useI18n();
  if (!data?.available || !data.history.length) return <p>{t('umad.unavailable')}</p>;
  const history = data.history;
  const ids = Object.keys(history[0].probabilities_next);
  const name = (id: string) => `${data.operator_names?.[id] || id} [${id}]`;
  const last = history[history.length - 1];
  const format = (x: number | null | undefined) => x == null ? '—' : x.toFixed(5);
  const creditRows = ids.map(id => {
    const exposure = history.reduce((s, r) => s + (r.exposures?.[id] || 0), 0);
    const credit = history.reduce((s, r) => s + (r.credit?.[id] || 0), 0);
    return {id, exposure, credit, mean: exposure ? credit / exposure : null};
  });
  return <>
    <p className="panel-description">{t('umad.probabilityHint')}</p>
    <LineChart series={ids.map((id, i) => ({label: name(id), className: `operator-color-${i % 8}`,
      points: history.map(r => ({x: r.generation, y: 100 * r.probabilities_next[id]})),
    }))} xLabel={t('chart.generation')} yLabel={t('umad.probability')} />
    <div className="table-scroll"><table className="parameter-table"><thead><tr>
      <th>{t('umad.operator')}</th><th>{t('umad.initialProbability')}</th><th>{t('umad.finalProbability')}</th>
    </tr></thead><tbody>{ids.map(id => <tr key={id}><td>{name(id)}</td>
      <td>{(100 * history[0].probabilities_next[id]).toFixed(3)}%</td>
      <td>{(100 * last.probabilities_next[id]).toFixed(3)}%</td></tr>)}</tbody></table></div>
    <h3>{t('umad.population')}</h3>
    <LineChart series={[{label: t('umad.success'), className: 'fit-series',
      points: history.filter(r => r.success_rate != null).map(r => ({x: r.generation, y: 100 * r.success_rate!})),
    }]} xLabel={t('chart.generation')} yLabel={t('umad.successPercent')} />
    <div className="table-scroll"><table className="parameter-table"><thead><tr>
      {['chart.generation','umad.mode','umad.improved','umad.tied','umad.worse','umad.gain','umad.median','umad.invalid','umad.unique'].map(k => <th key={k}>{t(k)}</th>)}
    </tr></thead><tbody>{history.map(r => <tr key={r.generation}>
      <td>{r.generation}</td><td>{r.mode}</td><td>{r.improved_children ?? '—'}</td>
      <td>{r.tied_children ?? '—'}</td><td>{r.worse_children ?? '—'}</td>
      <td>{format(r.mean_gain)}</td><td>{format(r.median_fitness)}</td>
      <td>{r.invalid_children ?? '—'}</td><td>{r.unique_genotypes ?? '—'}</td>
    </tr>)}</tbody></table></div>
    {history.some(r => r.mode === 'parent') && <>
      <h3>{t('umad.creditTitle')}</h3><p>{t('umad.creditHint')}</p>
      <table className="parameter-table"><thead><tr><th>{t('umad.operator')}</th>
        <th>{t('umad.exposures')}</th><th>{t('umad.meanCredit')}</th></tr></thead>
        <tbody>{creditRows.map(r => <tr key={r.id}><td>{name(r.id)}</td>
          <td>{r.exposure}</td><td>{format(r.mean)}</td></tr>)}</tbody></table>
    </>}
  </>;
}
