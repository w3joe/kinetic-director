import { useEffect, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Copy,
  Trash2,
  SlidersHorizontal,
  AudioLines,
  ScanEye,
  Clapperboard,
  UserRound,
  Boxes,
} from 'lucide-react'

export type Actor = {
  name: string
  voice?: string
  hair: string
  costume: string
  skin: string
  hair_color: string
  height: number
}
export type Camera = Record<string, string | number | boolean>
export type Direction = {
  subject?: string
  camera_overrides?: Camera
  emotion?: string
  dialogue?: string
  speaker?: string
  capture?: string
  set_design?: string
  sound?: string
}
type Setup = {
  world: {
    name: string
    weather: string
    props: { id: string; uid?: string; support?: string; state: string }[]
  }
  cinema: Camera
  voice: string
}
type Inspection = {
  performance?: { device: string; seconds_per_frame: number; peak_rss_kib: number }
  comparisons?: {
    subject: string
    difference: Record<string, number>
    palette: string[]
    reference_palette: string[]
  }[]
  contacts?: { uid: string; frame: number; distance_m: Record<string, number> }[]
  instances?: Record<string, [number, number, boolean]>[]
  issues: string[]
  corrections: string[]
  metrics: { median?: number; contrast?: number }
  alignment?: { closest_beat: number }
}
type Book = { timeline: Setup[]; catalogue: { id: string; label: string; tags: string }[] }
function useMedia<T>(url: string) {
  const [result, set] = useState<{ url: string; value: T }>()
  useEffect(() => {
    if (!url) return
    const abort = new AbortController()
    fetch(url, { signal: abort.signal })
      .then((r) => (r.ok ? r.json() : undefined))
      .then((value) => set({ url, value }))
      .catch(() => {})
    return () => abort.abort()
  }, [url])
  return result?.url === url ? result.value : undefined
}
export function Wave({ id }: { id: string }) {
  const data = useMedia<{ peaks: number[] }>(`/media/${id}/speech.json`)
  if (!data?.peaks?.length) return null
  return (
    <svg
      className="peaks"
      viewBox={`0 0 ${data.peaks.length} 100`}
      preserveAspectRatio="none"
      role="img"
      aria-label="Soundtrack waveform"
    >
      <path
        stroke="currentColor"
        strokeWidth=".83"
        d={data.peaks
          .map((v, i) => `M${i} ${50 - 49 * Math.sqrt(v)}v${Math.max(1, 98 * Math.sqrt(v))}`)
          .join(' ')}
      />
    </svg>
  )
}
const tools = [
  ['Scene', Clapperboard],
  ['Cast', UserRound],
  ['World', Boxes],
  ['Camera', SlidersHorizontal],
  ['Audio', AudioLines],
  ['Review', ScanEye],
] as const
const ranges: [string, string, number, number, number][] = [
  ['exposure', 'Exposure', -2, 2, 0.05],
  ['saturation', 'Saturation', 0, 1.5, 0.05],
  ['warmth', 'Warmth', -1, 1, 0.05],
  ['contrast', 'Contrast', -1, 1, 0.05],
  ['softness', 'Softness', 0.1, 1, 0.05],
  ['fill', 'Fill', 0.05, 1, 0.05],
  ['aperture', 'Aperture', 1.4, 22, 0.1],
  ['shutter', 'Shutter °', 0, 270, 5],
  ['handheld', 'Handheld', 0, 1, 0.05],
]
type Props = {
  id: string
  hasBook: boolean
  shot: Direction
  index: number
  cast: Actor[]
  durations: number[]
  disabled: boolean
  locked: boolean
  wholeLocked: boolean
  patch: (d: Direction) => void
  edit: (controls: object) => void
}
export function Production({
  id,
  hasBook,
  shot,
  index,
  cast,
  durations,
  disabled,
  locked,
  wholeLocked,
  patch,
  edit,
}: Props) {
  const [tab, select] = useState<string>('Scene')
  const [actors, change] = useState(cast)
  const [query, search] = useState('')
  const book = useMedia<Book>(hasBook ? `/media/${id}/production.json` : '')
  const qa = useMedia<{ shots: Inspection[]; vision?: string }>(hasBook ? `/media/${id}/review.json` : '')
  const setup = book?.timeline[index],
    report = qa?.shots[index]
  const lens = { ...setup?.cinema, ...shot.camera_overrides }
  const camera = (k: string, v: string | number | boolean) =>
    patch({ camera_overrides: { ...shot.camera_overrides, [k]: v } })
  function arrange(op: string) {
    const order = durations.map((_, i) => i + 1)
    if (op === 'duplicate') order.splice(index, 0, index + 1)
    else if (op === 'remove') order.splice(index, 1)
    else {
      const target = index + (op === 'earlier' ? -1 : 1)
      ;[order[index], order[target]] = [order[target], order[index]]
    }
    edit({ order })
  }
  const total = durations.reduce((a, b) => a + b, 0)
  return (
    <section className="production">
      <nav aria-label="Production tools">
        {tools.map(([name, Icon]) => (
          <button key={name} aria-pressed={tab === name} onClick={() => select(name)}>
            <Icon size={15} />
            {name}
          </button>
        ))}
      </nav>
      <fieldset disabled={disabled || locked}>
        {tab === 'Scene' && (
          <>
            <div className="tooltitle">Cut · Shot {String(index + 1).padStart(2, '0')}</div>
            <div className="trim">
              <button
                disabled={wholeLocked || !index}
                onClick={() => arrange('earlier')}
                aria-label="Move shot earlier"
              >
                <ArrowLeft />
              </button>
              <button
                disabled={wholeLocked || index === durations.length - 1}
                onClick={() => arrange('later')}
                aria-label="Move shot later"
              >
                <ArrowRight />
              </button>
              <button
                disabled={wholeLocked || durations.length >= 40 || total + durations[index] > 300}
                onClick={() => arrange('duplicate')}
                title="Duplicate shot"
              >
                <Copy />
                Copy
              </button>
              <button
                disabled={wholeLocked || total - durations[index] < 6}
                onClick={() => arrange('remove')}
                aria-label="Remove shot from new cut"
              >
                <Trash2 />
              </button>
            </div>
            <label>
              Expression
              <select value={shot.emotion || 'neutral'} onChange={(e) => patch({ emotion: e.target.value })}>
                {['neutral', 'joy', 'sorrow', 'fear', 'anger', 'surprise', 'doubt', 'calm'].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            <label>
              Motion clip
              <input
                type="text"
                value={shot.capture || ''}
                maxLength={48}
                placeholder="Local clip ID"
                onChange={(e) => patch({ capture: e.target.value.replace(/[^a-zA-Z0-9_-]/g, '') })}
              />
            </label>
          </>
        )}
        {tab === 'Cast' && (
          <>
            {actors.length === 0 && <p>No people were cast in this film.</p>}
            {actors.map((a, i) => {
              const update = (d: Partial<Actor>) =>
                change(actors.map((v, k) => (i === k ? { ...v, ...d } : v)))
              return (
                <div key={i}>
                  <div className="tooltitle">{a.name}</div>
                  <label>
                    Height
                    <input
                      type="range"
                      min=".7"
                      max="2.3"
                      step=".01"
                      value={a.height}
                      onChange={(e) => update({ height: +e.target.value })}
                    />
                    <span>{a.height} m</span>
                  </label>
                  <label>
                    Hair
                    <select value={a.hair} onChange={(e) => update({ hair: e.target.value })}>
                      {['short', 'bob', 'bare', 'bun', 'coil'].map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </label>
                  {(['hair_color', 'skin', 'costume'] as const).map((k) => (
                    <label key={k}>
                      {k === 'hair_color' ? 'Hair colour' : k === 'skin' ? 'Skin' : 'Costume'}
                      <input type="color" value={a[k]} onChange={(e) => update({ [k]: e.target.value })} />
                    </label>
                  ))}
                  <label>
                    Voice
                    <select
                      value={a.voice || (i ? 'am_michael' : 'af_heart')}
                      onChange={(e) => update({ voice: e.target.value })}
                    >
                      {['af_heart', 'am_michael', 'bf_emma', 'bm_george', 'af_bella', 'am_puck'].map((x) => (
                        <option key={x} value={x}>
                          {x.slice(3)} · {x[0] === 'b' ? 'UK' : 'US'}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              )
            })}
            {!!actors.length && (
              <button
                disabled={wholeLocked || JSON.stringify(actors) === JSON.stringify(cast)}
                onClick={() => edit({ cast: actors })}
              >
                Update cast across film
              </button>
            )}
          </>
        )}
        {tab === 'World' && (
          <>
            <div className="tooltitle">
              {setup ? `${setup.world.name} · ${setup.world.weather}` : 'Set design'}
            </div>
            <label className="beatInput">
              Location, props and weather
              <textarea
                value={shot.set_design || ''}
                maxLength={180}
                placeholder="An airy workshop with a clock and shelves"
                onChange={(e) => patch({ set_design: e.target.value.replace(/[\r\n]/g, ' ') })}
              />
            </label>
            <p>
              {setup?.world.props
                .map(
                  (p) =>
                    (p.uid ? p.uid + ' (' + p.id + ')' : p.id) +
                    (p.support ? ' on ' + p.support : '') +
                    (p.state === 'intact' ? '' : ' · ' + p.state),
                )
                .join(', ')}
            </p>
            {book && (
              <>
                <input
                  type="search"
                  aria-label="Find local props"
                  placeholder="Find props"
                  value={query}
                  onChange={(e) => search(e.target.value)}
                />
                <div className="catalog">
                  {book.catalogue
                    .filter((a) =>
                      (a.label + ' ' + a.tags + ' ' + a.id).toLowerCase().includes(query.toLowerCase()),
                    )
                    .map((a) => (
                      <button
                        key={a.id}
                        onClick={() =>
                          patch({
                            set_design: [shot.set_design, a.id].filter(Boolean).join(', ').slice(0, 180),
                          })
                        }
                      >
                        + {a.label}
                      </button>
                    ))}
                </div>
              </>
            )}
          </>
        )}
        {tab === 'Camera' && (
          <>
            <div className="tooltitle">Lens & grade</div>
            {['lead', 'partner', 'pair'].includes(shot.subject || '') && (
              <p>Motion blur is disabled on character shots to keep rigs visible in CUDA renders.</p>
            )}
            {ranges
              .filter(([k]) => k !== 'shutter' || !['lead', 'partner', 'pair'].includes(shot.subject || ''))
              .map(([k, label, min, max, step]) => (
                <label key={k}>
                  {label}
                  <input
                    type="range"
                    min={min}
                    max={max}
                    step={step}
                    value={Number(lens[k] ?? min)}
                    onChange={(e) => camera(k, +e.target.value)}
                  />
                  <span>{lens[k] === undefined ? 'Auto' : Number(lens[k]).toFixed(2)}</span>
                </label>
              ))}
            {['focus', 'viewpoint'].map((k, i) => (
              <label key={k}>
                {i ? 'Perspective' : 'Focus'}
                <select value={String(lens[k] ?? '')} onChange={(e) => camera(k, e.target.value)}>
                  {(i ? ['eye', 'high', 'low'] : ['follow', 'deep', 'rack']).map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
            ))}
            <label>
              Auto exposure
              <input
                type="checkbox"
                checked={Boolean(lens.auto ?? true)}
                onChange={(e) => camera('auto', e.target.checked)}
              />
            </label>
            <button onClick={() => patch({ camera_overrides: {} })}>Use director settings</button>
          </>
        )}
        {tab === 'Audio' && (
          <>
            <div className="tooltitle">Mix & dialogue</div>
            <audio controls preload="none" src={`/media/${id}/First-Light.wav`} />
            <label>
              Speaker
              <select value={shot.speaker || 'lead'} onChange={(e) => patch({ speaker: e.target.value })}>
                <option value="lead">{cast[0]?.name || 'Voice 1'}</option>
                <option value="partner">{cast[1]?.name || 'Voice 2'}</option>
                <option value="narrator">Narrator</option>
              </select>
            </label>
            <label className="beatInput">
              Line · {durations[index]} s
              <textarea
                value={shot.dialogue || ''}
                maxLength={200}
                placeholder="Spoken words only"
                onChange={(e) => patch({ dialogue: e.target.value.replace(/[\n\r]/g, ' ') })}
              />
            </label>
            <p>
              {shot.sound === 'silence'
                ? 'Silence mutes dialogue too. Change the mix below to hear speech.'
                : 'Allow about two words per second. An empty line leaves the shot unvoiced.'}
            </p>
          </>
        )}
      </fieldset>
      {tab === 'Review' && (
        <>
          <div className="tooltitle">Frame inspection</div>
          {report ? (
            <>
              <p>{qa?.vision || 'Geometry and image analysis'}</p>
              {report.metrics.median != null && (
                <p>
                  Median {report.metrics.median} / 255 · Contrast {report.metrics.contrast}
                </p>
              )}
              {report.performance && (
                <p>
                  {report.performance.device} · {report.performance.seconds_per_frame.toFixed(2)} s/frame ·{' '}
                  {(report.performance.peak_rss_kib / 1048576).toFixed(2)} GiB peak process RSS
                </p>
              )}
              {report.instances?.length ? (
                <details>
                  <summary>Staging and grip checks</summary>
                  {report.instances.map((frame, i) => (
                    <p key={i}>
                      {['Opening', 'Middle', 'End'][i]} ·{' '}
                      {Object.entries(frame)
                        .filter(([, p]) => p[2])
                        .map(([name]) => name)
                        .join(', ') || 'No tracked objects in frame'}
                    </p>
                  ))}
                  {report.contacts?.map((v, i) => (
                    <p key={i}>
                      {v.uid} · frame {v.frame} ·{' '}
                      {Object.entries(v.distance_m)
                        .map(([role, d]) => role + ' ' + (1000 * d).toFixed(1) + ' mm')
                        .join(' / ')}
                    </p>
                  ))}
                </details>
              ) : null}
              {report.comparisons?.map((v, i) => (
                <details key={i}>
                  <summary>
                    Study {i + 1} · {v.subject}
                  </summary>
                  {['Study', 'Render'].map((name, j) => (
                    <p key={name}>
                      {name}{' '}
                      {(j ? v.palette : v.reference_palette).map((colour, k) => (
                        <span
                          key={k}
                          title={colour}
                          style={{ display: 'inline-block', width: 16, height: 14, background: colour }}
                        />
                      ))}
                    </p>
                  ))}
                  <p>Render minus reference</p>
                  {Object.entries(v.difference).map(([field, n]) => (
                    <p key={field}>
                      {field.replaceAll('_', ' ')} · {n}
                    </p>
                  ))}
                </details>
              ))}
              {report.corrections.map((v, i) => (
                <p className="corrected" key={i}>
                  {v}
                </p>
              ))}
              {report.issues.length ? (
                report.issues.map((v, i) => (
                  <p className="flagged" key={i}>
                    {v}
                  </p>
                ))
              ) : (
                <p>No warnings on sampled frames.</p>
              )}
            </>
          ) : (
            <p>Render a new board to inspect this shot.</p>
          )}
        </>
      )}
      {wholeLocked && !disabled && (
        <p>Apply or reset pending edits and unlock all shots before changing the cast or cut.</p>
      )}
    </section>
  )
}
