import type { ReactNode } from 'react'

export type WarRoomTabId = 'research' | 'map' | 'brief' | 'process'

const TABS: Array<{ id: WarRoomTabId; label: string }> = [
  { id: 'research', label: '연구 리포트' },
  { id: 'map', label: '지도 / 최신 스냅샷' },
  { id: 'brief', label: '하우스 브리프' },
  { id: 'process', label: 'AI 분석 과정' },
]

export function WarRoomTabs({ activeTab, onChange, children }: { activeTab: WarRoomTabId; onChange: (tab: WarRoomTabId) => void; children: ReactNode }) {
  return (
    <section className="warroom-tabs-shell">
      <div className="warroom-tab-list" role="tablist" aria-label="WarRoom views">
        {TABS.map((tab) => (
          <button key={tab.id} type="button" role="tab" aria-selected={activeTab === tab.id} className={activeTab === tab.id ? 'warroom-tab active' : 'warroom-tab'} onClick={() => onChange(tab.id)}>
            {tab.label}
          </button>
        ))}
      </div>
      <div className="warroom-tab-panel" role="tabpanel">
        {children}
      </div>
    </section>
  )
}
