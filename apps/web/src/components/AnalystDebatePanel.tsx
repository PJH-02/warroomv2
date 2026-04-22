import type { DebateConsequenceItem } from '../contracts'
import type { DebateMessage } from '../viewModels/sessionViewModel'
import { formatPhaseLabel, formatRoleLabel } from '../viewModels/sessionViewModel'

export function AnalystDebatePanel({ messages, consequences }: { messages: DebateMessage[]; consequences: DebateConsequenceItem[] }) {
  return (
    <section className="panel" aria-labelledby="analysis-process-title">
      <div className="panel-heading">
        <p className="eyebrow">Analyst debate process</p>
        <h2 id="analysis-process-title">애널리스트 토론 과정</h2>
      </div>
      <div className="content-grid analyst-process-grid">
        <ol className="conversation-list">
          {messages.length ? messages.map((message) => (
            <li key={message.id} className="turn-card">
              <span className="role-label">{formatRoleLabel(message.role)}</span>
              <span className="phase-label">{formatPhaseLabel(message.phase)}</span>
              <span className="turn-text">{message.text}</span>
            </li>
          )) : <li className="empty-state">분석 대화는 실행 후 표시됩니다.</li>}
        </ol>
        <ol className="conversation-list">
          {consequences.length ? consequences.map((item) => (
            <li key={item.id} className="turn-card">
              <span className="role-label">{item.label}</span>
              <span className="phase-label">{item.type}</span>
              <span className="turn-text">{item.summary}</span>
            </li>
          )) : <li className="empty-state">결과 추적은 실행 후 표시됩니다.</li>}
        </ol>
      </div>
    </section>
  )
}
