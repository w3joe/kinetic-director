import { useState } from 'react'
import { BookOpen, Check, ExternalLink, Search } from 'lucide-react'
export type Packet = {
  research_id: string
  topic: string
  method: string
  selected?: number
  date: string
  sources: { title: string; url: string; note: string }[]
  ideas: { title: string; premise: string; detail: string; visual: string; sources: number[] }[]
}
function Evidence({ packet, pick }: { packet: Packet; pick: number }) {
  const idea = packet.ideas[pick - 1]
  return (
    <div className="evidence">
      <small>Research note · check against source</small>
      <p>{idea.detail}</p>
      {idea.sources.map((n) => {
        const ref = packet.sources[n - 1]
        return (
          <details key={n}>
            <summary>
              [{n}] {ref.title}
            </summary>
            <p>{ref.note}</p>
            <a target="_blank" rel="noreferrer" href={ref.url}>
              Open source <ExternalLink size={12} />
            </a>
          </details>
        )
      })}
      <small>Suggested image</small>
      <p>{idea.visual}</p>
    </div>
  )
}
export function References({ packet }: { packet: Packet }) {
  const pick = packet.selected || 1
  return (
    <details className="treatment researchSaved">
      <summary>Story research · {packet.ideas[pick - 1].title}</summary>
      <small>
        {packet.topic} · {packet.method} · {packet.date.slice(0, 10)}
      </small>
      <Evidence packet={packet} pick={pick} />
    </details>
  )
}
export function Research({
  selection,
  setSelection,
  disabled,
}: {
  selection?: Packet
  setSelection: (v?: Packet) => void
  disabled: boolean
}) {
  const [topic, write] = useState(''),
    [key, load] = useState(''),
    [waiting, setWaiting] = useState(false),
    [error, warn] = useState(''),
    [result, show] = useState<Packet>()
  const data = result ?? selection
  async function run(saved: boolean) {
    setWaiting(true)
    warn('')
    try {
      const res = await fetch('/api/research' + (saved ? '/get' : ''), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(saved ? { research_id: key.trim() } : { topic: topic.trim() }),
      })
      const x = await res.json()
      if (!res.ok) throw Error(x.error)
      show(x)
      setSelection(undefined)
    } catch (e) {
      warn(String(e))
    } finally {
      setWaiting(false)
    }
  }
  return (
    <details className="research">
      <summary>
        <BookOpen size={15} /> Story research{' '}
        {selection?.selected ? '· ' + selection.ideas[selection.selected - 1].title : '· optional'}
      </summary>
      <p>
        Search sends only this public topic to Wikipedia and OpenAlex. PPLX 27B develops the ideas on this
        workstation.
      </p>
      <div className="lookup">
        <input
          aria-label="Public topic"
          placeholder="Public topic, e.g. tidal islands"
          value={topic}
          disabled={waiting}
          maxLength={180}
          onChange={(e) => write(e.target.value)}
        />
        <button disabled={disabled || waiting || topic.trim().length < 3} onClick={() => run(false)}>
          <Search size={14} />
          Find ideas
        </button>
      </div>
      <div className="lookup">
        <input
          aria-label="Portable research ID"
          placeholder="Or paste a Portable research ID"
          value={key}
          disabled={waiting}
          onChange={(e) => load(e.target.value)}
        />
        <button disabled={disabled || waiting || key.trim().length !== 16} onClick={() => run(true)}>
          Open saved
        </button>
      </div>
      <div role="status">{waiting ? 'Reading sources and developing three ideas…' : error}</div>
      {data && (
        <>
          <small>
            {data.method} · {data.sources.length} sources · {data.research_id}
          </small>
          {data.ideas.map((p, i) => {
            const active = selection?.selected === i + 1 && data.research_id === selection.research_id
            return (
              <article key={i} className={active ? 'chosen' : ''}>
                <strong>
                  {i + 1}. {p.title}
                </strong>
                <p>{p.premise}</p>
                <Evidence packet={data} pick={i + 1} />
                <button
                  disabled={disabled || waiting}
                  aria-pressed={active}
                  onClick={() => setSelection(active ? undefined : { ...data, selected: i + 1 })}
                >
                  {active && <Check size={14} />}
                  {active ? 'Selected · remove' : 'Use this idea'}
                </button>
              </article>
            )
          })}
        </>
      )}
    </details>
  )
}
