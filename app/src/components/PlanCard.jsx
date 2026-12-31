import Icon from './Icons.jsx'
import { useAdvanced } from '../lib/advanced.js'
import { plainText } from '../lib/plain.js'
import { STAGE_LABELS, planProgress } from '../state.js'

const MARKER = {
  done: <Icon name="check" size={9} />,
  in_progress: <i />,
  pending: '',
  blocked: '!',
}

export default function PlanCard({ items }) {
  const progress = planProgress(items)
  const advanced = useAdvanced()
  return (
    <article className="card plan-card">
      <header className="plan-head">
        <span className="plan-title">
          <Icon name="list" size={12} />
          <span className="eyebrow">plano</span>
        </span>
        <span className="plan-count">
          {progress.done}/{progress.total}
        </span>
      </header>
      <div className="plan-progress">
        <span style={{ width: `${progress.pct}%` }} />
      </div>
      <ul className="plan-list">
        {items.map((item) => {
          const status = item.status === 'in_progress' ? 'active' : item.status
          return (
            <li key={item.id} className={`plan-item ${status}`}>
              <span className="plan-marker">{MARKER[item.status] ?? ''}</span>
              <span className="plan-copy">
                <span className="plan-label">{advanced ? item.title : plainText(item.title)}</span>
                {advanced && item.note && <span className="plan-note">{item.note}</span>}
              </span>
              {advanced && <span className="plan-stage">{STAGE_LABELS[item.stage] || item.stage}</span>}
            </li>
          )
        })}
      </ul>
    </article>
  )
}
