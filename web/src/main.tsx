import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Aperture,
  Clapperboard,
  RadioTower,
  ArrowUp,
  Box,
  Check,
  ChevronLeft,
  ChevronRight,
  Columns2,
  Download,
  Film,
  FolderOpen,
  Gpu,
  Lock,
  LockOpen,
  Pause,
  Play,
  Plus,
  SlidersHorizontal,
  Sparkles,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react'
import './style.css'

type Shot = {
  rim: string
  key: string
  backdrop: string
  focus: string
  move: string
  lens: number
  angle: number
  power: number
  travel: number
  reveal: number
  hold: number
  title: string
  finish: string
  seconds?: number
  beat?: string
}
type Output = { id: string; quality: string; seconds: number; reused: number; backend: string }
type Take = {
  id: string
  base: string | null
  asset: { name: string; assembly: boolean; story?: boolean; parts?: string[] }
  shots: Shot[]
  outputs: Record<string, Output>
  stats: { model: string; seconds: number } | null
  origin: string
  note: string
}
type State = {
  takes: Take[]
  locks: number[]
  assets: string[]
  defaultBrief: string
  shortBrief?: string
  metrics: { device: string; gpu: number; available: number; total: number }
  job: { id: string; state: string; error: string; phase: string; done: number; total: number } | null
}
const SHORT_BRIEF =
  'Last Signal. At midnight, a silent observatory waits under an indigo sky. A warm pulse flickers across the console. The dish turns toward the source. The stars answer. Use slow camera moves and hold the final image. Total duration 30 seconds.'
const SHORT_BEATS = ['Observatory', 'Transmission', 'Alignment', 'Response']
function timeline(t?: Take) {
  if (t?.asset.name !== 'signal') return [0, 72, 120, 216, 288]
  const boundaries = [0]
  for (const shot of t.shots) boundaries.push(boundaries.at(-1)! + (shot.seconds ?? 5) * 24)
  return boundaries
}
function shotIndex(at: number, cuts: number[]) {
  const i = cuts.findIndex((end) => end > at)
  return i < 0 ? 3 : Math.max(0, i - 1)
}
// Align comparison by progress within each scene, even when its duration changed.
function mapFrame(at: number, from: number[], to: number[]) {
  const i = shotIndex(at, from)
  const fraction = (at - from[i]) / (from[i + 1] - from[i] - 1)
  return to[i] + Math.round(fraction * (to[i + 1] - to[i] - 1))
}
const fmt = (v: number) => String(v).padStart(2, '0')
function output(t?: Take) {
  return t && (t.outputs.final || t.outputs.preview || t.outputs.board || t.outputs.project)
}
function movie(o?: Output) {
  return o && ['preview', 'final'].includes(o.quality)
}
function media(o: Output, name: string) {
  return '/media/' + o.id + '/' + name
}
function App() {
  const [sound, setSound] = useState(false)
  const [data, set] = useState<State>(),
    [error, err] = useState(''),
    [choice, choose] = useState(''),
    [compare, split] = useState(false),
    [playing, play] = useState(false),
    [position, seek] = useState(167),
    [notes, setNotes] = useState<Record<number, string>>({}),
    [modal, open] = useState(false),
    [brief, describe] = useState(''),
    [asset, pick] = useState('umbra'),
    [saving, save] = useState(false),
    [menu, showMenu] = useState(false)
  const [refId, refChoice] = useState(''),
    [drafts, setDrafts] = useState<Record<number, Partial<Shot>>>({}),
    [dismissed, dismiss] = useState('')
  const video = useRef<HTMLVideoElement>(null),
    reference = useRef<HTMLVideoElement>(null),
    menuRoot = useRef<HTMLDivElement>(null)
  const [framesOnly, setFramesOnly] = useState(false)
  async function refresh() {
    try {
      const r = await fetch('/api/state')
      if (!r.ok) throw Error('Review service unavailable')
      set(await r.json())
    } catch (e) {
      err(String(e))
    }
  }
  useEffect(() => {
    refresh()
    const t = setInterval(refresh, 2200)
    return () => clearInterval(t)
  }, [])
  const all = data?.takes || [],
    last = all.at(-1),
    take = all.find((t) => t.id === choice) || last,
    out = output(take)
  const short = take?.asset.name === 'signal'
  const shots = short
    ? (take.asset.parts ?? SHORT_BEATS)
    : ['First light', 'Match cut', take?.asset.assembly ? 'Assembly' : 'Orbit', 'Hero']
  const cuts = timeline(take)
  const total = cuts[4],
    endFrame = total - 1
  const frame = Math.min(position, endFrame)
  const still = short ? shots.map((_, i) => Math.round((cuts[i] + cuts[i + 1] - 1) / 2)) : [71, 72, 167, 285]
  const filename = short ? 'Last-Signal' : 'First-Light'
  const candidates = all.filter(
    (t) => t !== take && t.asset.name === take?.asset.name && output(t)?.quality !== 'project',
  )
  const previous =
      candidates.find((t) => t.id === refId) ||
      candidates.find((t) => t.id === take?.base) ||
      candidates.at(-1),
    other = output(previous)
  const referenceCuts = timeline(previous)
  const referenceFrame = mapFrame(frame, cuts, referenceCuts)
  const isSplit = !!(compare && other && other.quality !== 'project' && out?.quality !== 'project')
  const busy = data?.job?.state === 'running' || saving,
    readonly = busy || take !== last
  const index = shotIndex(frame, cuts),
    s = take?.shots[index],
    archived = take !== last,
    lock = !archived && data?.locks.includes(index + 1)
  const draft = drafts[index] || {},
    note = notes[index] || ''
  function adjust(next: Partial<Shot>) {
    setDrafts((d) => ({ ...d, [index]: next }))
  }
  function write(next: string) {
    setNotes((d) => ({ ...d, [index]: next }))
  }
  const changes = Object.fromEntries(Object.entries(draft).filter(([k, v]) => s?.[k as keyof Shot] !== v))
  const canPlay = movie(out) && (!isSplit || movie(other))
  const manual = { ...s, ...draft } as Shot
  const invalidTitle =
    !!draft.title && !(short ? /^[A-Za-z0-9 .+/'!?-]*$/ : /^[A-Za-z0-9 .+/-]*$/).test(draft.title)
  const initializing = !data && !error
  const thumb = (o: Output, i: number) => media(o, 'shot-' + (i + 1) + '.jpg')
  const priorTake = useRef<Take | undefined>(undefined)
  function scrub(n: number) {
    if (!canPlay) n = still[shotIndex(n, cuts)]
    play(false)
    seek(Math.max(0, Math.min(endFrame, n)))
  }
  useEffect(() => {
    const old = priorTake.current
    if (take) {
      if (old && old.asset.name === take.asset.name)
        seek((f) => mapFrame(Math.min(f, timeline(old)[4] - 1), timeline(old), cuts))
      else seek(still[2])
      priorTake.current = take
    }
    setDrafts({})
    setNotes({})
  }, [take?.id])
  useEffect(() => {
    const close = (e: PointerEvent) => {
      if (!menuRoot.current?.contains(e.target as Node)) showMenu(false)
    }
    window.addEventListener('pointerdown', close)
    return () => window.removeEventListener('pointerdown', close)
  }, [])
  useEffect(() => {
    play(false)
    setFramesOnly(false)
  }, [out?.id, isSplit, other?.id])
  useEffect(() => {
    if (playing) return
    for (const el of [video.current, reference.current]) {
      const target = (el === reference.current ? referenceFrame : frame) / 24
      if (el && Math.abs(el.currentTime - target) > 0.001) el.currentTime = target
    }
  }, [playing, frame, isSplit, out?.id, other?.id])
  useEffect(() => {
    if (!playing || !canPlay) return
    // The active take drives the reference video, including after frame-by-frame seeks.
    const v = video.current,
      r = reference.current
    if (!framesOnly && v) {
      let active = true,
        id: number
      for (const el of [v, r])
        if (el) {
          el.currentTime = (el === r ? referenceFrame : frame) / 24
          el.play().catch(() => {
            if (active) setFramesOnly(true)
          })
        }
      const loop = () => {
        if (!v.paused) {
          const now = Math.min(endFrame, Math.floor(v.currentTime * 24))
          if (r) {
            const shot = shotIndex(now, cuts)
            const speed = (referenceCuts[shot + 1] - referenceCuts[shot]) / (cuts[shot + 1] - cuts[shot])
            if (r.playbackRate !== speed) r.playbackRate = speed
            const target = mapFrame(now, cuts, referenceCuts) / 24
            if (!r.seeking && Math.abs(target - r.currentTime) > 1 / 24) r.currentTime = target
          }
          seek(now)
        }
        id = requestAnimationFrame(loop)
      }
      id = requestAnimationFrame(loop)
      return () => {
        active = false
        cancelAnimationFrame(id)
        v.pause()
        r?.pause()
      }
    }
    // Use rendered PNGs when the browser cannot decode the H.264 output.
    const start = performance.now() - (frame * 1000) / 24
    const timer = setInterval(() => {
      const f = Math.floor(((performance.now() - start) * 24) / 1000)
      seek(Math.min(endFrame, f))
      if (f >= endFrame) play(false)
    }, 1000 / 24)
    return () => clearInterval(timer)
  }, [playing, framesOnly, isSplit, out?.id, other?.id, canPlay])
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        showMenu(false)
        open(false)
        return
      }
      if (!canPlay || modal || (e.target as HTMLElement).closest('input,textarea,select,button')) return
      if (e.code === 'Space') {
        e.preventDefault()
        toggle()
      }
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault()
        scrub(frame + (e.key === 'ArrowLeft' ? -1 : 1))
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })
  function toggle() {
    if (frame === endFrame && !playing) scrub(0)
    play(!playing)
  }
  async function post(path: string, body: object) {
    save(true)
    err('')
    try {
      const res = await fetch('/api/' + path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      const obj = await res.json()
      if (!res.ok) throw Error(obj.error)
      showMenu(false)
      if (path === 'start') {
        open(false)
        choose('')
        showMenu(false)
        write('')
        adjust({})
        play(false)
      }
      await refresh()
    } catch (e) {
      err(String(e))
    } finally {
      save(false)
    }
  }
  function render(quality: string) {
    post('start', { action: 'render', base: take?.id, quality })
  }
  function revise(controls?: Partial<Shot>) {
    post('start', {
      action: 'revise',
      base: take?.id,
      shot: index + 1,
      note: controls ? 'Inspector adjustment' : note,
      controls,
      quality: 'preview',
    })
  }
  function viewer(o: Output, t: Take) {
    const label = 'Take ' + fmt(all.indexOf(t) + 1)
    const displayFrame = t === take ? frame : referenceFrame
    if (o.quality === 'project')
      return <div className="placeholder">Blender project ready. Render a preview to review it here.</div>
    const stillSrc =
      canPlay && movie(o)
        ? media(o, 'frames/' + String(displayFrame + 1).padStart(4, '0') + '.png')
        : thumb(o, index)
    return (
      <div className="screen" key={o.id}>
        {isSplit && <b>{label}</b>}
        {canPlay && movie(o) && !framesOnly ? (
          <video
            muted={!sound || t !== take}
            preload="auto"
            playsInline
            key={o.id}
            ref={t === take ? video : reference}
            src={media(o, 'First-Light.mp4')}
            onLoadedMetadata={(e) => {
              e.currentTarget.currentTime = displayFrame / 24
            }}
            onEnded={() => {
              if (t === take) {
                seek(endFrame)
                play(false)
              }
            }}
            onError={() => setFramesOnly(true)}
          />
        ) : (
          <img src={stillSrc} alt={label + ' ' + shots[index]} />
        )}
      </div>
    )
  }
  const prompts = useRef<Record<string, string>>({})
  function selectAsset(name: string) {
    prompts.current[asset] = brief
    pick(name)
    describe(
      prompts.current[name] ??
        (name === 'signal'
          ? (data?.shortBrief ?? SHORT_BRIEF)
          : name === 'umbra'
            ? data?.defaultBrief || ''
            : 'Start with a solar eclipse. Match the rim to the product, then orbit slowly around its silhouette and finish on a clean hero shot.'),
    )
  }
  const startNew = () => {
    play(false)
    prompts.current = {}
    pick(short ? 'signal' : 'umbra')
    describe(short ? (data?.shortBrief ?? SHORT_BRIEF) : data?.defaultBrief || '')
    open(true)
    err('')
  }
  const job = data?.job,
    jobError = job?.id !== dismissed && job?.error
  return (
    <>
      <header>
        <div className="brand">
          <Aperture size={23} />
          kinetic
        </div>
        <span className="rule" />
        <span className="projectName">
          {short
            ? 'Last Signal'
            : take?.asset.name === 'umbra'
              ? 'First Light'
              : take?.asset.name || 'Screening room'}
        </span>
        <div className="spacer" />
        <button className="quiet" onClick={startNew} disabled={busy || !data}>
          <Plus /> New film
        </button>
        {take && (
          <div className="relative" ref={menuRoot}>
            <button aria-expanded={menu} className="accent" onClick={() => showMenu(!menu)}>
              <Download /> Export
            </button>
            {menu && out && (
              <div className="popup">
                <button onClick={() => post('open', { id: out.id })}>
                  <FolderOpen /> Open on workstation
                </button>
                <a href={media(out, 'First-Light.blend')} download={filename + '.blend'}>
                  Blender project
                </a>
                {movie(out) && (
                  <a href={media(out, 'First-Light.mp4')} download={filename + '.mp4'}>
                    Film · {out.quality === 'final' ? '1080p' : '432p'}
                  </a>
                )}
                <a href={media(out, 'First-Light.wav')} download={filename + '.wav'}>
                  Score · WAV
                </a>
                {out.quality !== 'project' && (
                  <a href={media(out, 'board.jpg')} download={filename + '-board.jpg'}>
                    Storyboard · JPG
                  </a>
                )}
                {movie(out) && (
                  <a
                    href={media(out, 'frames/' + String(frame + 1).padStart(4, '0') + '.png')}
                    download={filename + '-' + (frame + 1) + '.png'}
                  >
                    Current frame · PNG
                  </a>
                )}
                <button disabled={readonly} onClick={() => render('final')}>
                  Render 1080p master
                </button>
              </div>
            )}
          </div>
        )}
      </header>
      {job?.state === 'running' && (
        <div className="progress">
          <i style={{ width: job.total ? (job.done / job.total) * 100 + '%' : '4%' }} />
          {job.phase}
          <span>{job.total ? job.done + ' / ' + job.total + ' frames' : ''}</span>
        </div>
      )}
      {(error || jobError) && !modal && (
        <div role="alert">
          {error || jobError}
          <button
            onClick={() => {
              err('')
              dismiss(job?.id || '')
            }}
            aria-label="Dismiss"
          >
            <X />
          </button>
        </div>
      )}
      {take && out && s ? (
        <main>
          <div className="edit">
            <div className="toolbar">
              <select
                aria-label="Take"
                value={take.id}
                onChange={(e) => {
                  play(false)
                  refChoice('')
                  choose(e.target.value === last?.id ? '' : e.target.value)
                  split(false)
                }}
              >
                {all.map((t, i) => (
                  <option key={t.id} value={t.id}>
                    Take {fmt(i + 1)}
                    {t.asset.name === 'signal' ? ' · Short' : ''}
                  </option>
                ))}
              </select>
              <span className="time">
                {out.quality === 'final' ? '1080p' : out.quality === 'preview' ? '432p' : out.quality} · 24
                fps
              </span>
              <div className="spacer" />
              {isSplit && (
                <select
                  aria-label="Reference take"
                  value={previous?.id}
                  onChange={(e) => {
                    play(false)
                    refChoice(e.target.value)
                  }}
                >
                  {all.map(
                    (t, i) =>
                      candidates.includes(t) && (
                        <option key={t.id} value={t.id}>
                          vs {fmt(i + 1)}
                        </option>
                      ),
                  )}
                </select>
              )}
              <button
                disabled={!previous || other?.quality === 'project' || out.quality === 'project'}
                aria-pressed={isSplit}
                onClick={() => {
                  play(false)
                  split(!compare)
                }}
              >
                <Columns2 /> Compare
              </button>
            </div>
            <div className={'monitor ' + (isSplit ? 'dual' : '')}>
              {isSplit && previous && other && viewer(other, previous)}
              {viewer(out, take)}
            </div>
            <div className="transport">
              <div className="time">
                <strong>
                  {fmt(Math.floor(frame / 24))}:{fmt(frame % 24)}
                </strong>{' '}
                / {fmt(total / 24)}:00
              </div>
              <div className="group">
                {canPlay && !framesOnly && (
                  <button
                    aria-label={sound ? 'Mute' : 'Enable sound'}
                    aria-pressed={sound}
                    onClick={() => setSound(!sound)}
                  >
                    {sound ? <Volume2 /> : <VolumeX />}
                  </button>
                )}
                <button
                  aria-label="Previous shot"
                  disabled={index === 0}
                  onClick={() => scrub(still[Math.max(0, index - 1)])}
                >
                  <ChevronLeft />
                </button>
                {canPlay ? (
                  <button className="play" aria-label={playing ? 'Pause' : 'Play'} onClick={toggle}>
                    {playing ? <Pause /> : <Play />}
                  </button>
                ) : isSplit || archived ? (
                  <span className="time">Stills</span>
                ) : (
                  <button disabled={readonly} onClick={() => render('preview')}>
                    Render preview
                  </button>
                )}
                <button
                  aria-label="Next shot"
                  disabled={index === 3}
                  onClick={() => scrub(still[Math.min(3, index + 1)])}
                >
                  <ChevronRight />
                </button>
              </div>
              <span className="time">F {String(frame + 1).padStart(3, '0')}</span>
            </div>
            <div className="track">
              <div className="ruler">
                {cuts.map((c) => (
                  <span key={c} style={{ left: (c / total) * 100 + '%' }}>
                    {fmt(c / 24)}s
                  </span>
                ))}
              </div>
              <input
                aria-label="Timeline"
                disabled={!canPlay}
                type="range"
                min="0"
                max={endFrame}
                value={frame}
                onChange={(e) => scrub(+e.target.value)}
              />
              <div className="clips">
                {shots.map((n, i) => (
                  <button
                    key={n}
                    aria-label={n}
                    aria-pressed={i === index}
                    onClick={() => scrub(still[i])}
                    style={{ flex: cuts[i + 1] - cuts[i] }}
                  >
                    {out.quality !== 'project' && <img alt="" src={thumb(out, i)} />}
                    <span>
                      {fmt(i + 1)} <em>{n}</em>
                    </span>
                    {!archived && data?.locks.includes(i + 1) && <Lock />}
                  </button>
                ))}
              </div>
              <i className="needle" style={{ left: (frame / endFrame) * 100 + '%' }} />
            </div>
            <div className="credit">
              <span>
                {take.stats
                  ? take.stats.model + ' · ' + take.stats.seconds + 's'
                  : take.origin + ' · manual'}{' '}
              </span>
              <span>
                {out.backend} · {out.seconds}s · {out.reused} cached frames
              </span>
            </div>
          </div>
          <aside>
            <div className="title">
              <span>SHOT {fmt(index + 1)}</span>
              {archived ? (
                <button
                  className="lock"
                  onClick={() => {
                    choose('')
                    split(false)
                  }}
                >
                  Latest take
                </button>
              ) : (
                <button
                  className="lock"
                  aria-pressed={lock}
                  disabled={readonly}
                  aria-label={lock ? 'Unlock shot' : 'Lock shot'}
                  onClick={() =>
                    post('locks', {
                      numbers: lock
                        ? data!.locks.filter((n) => n !== index + 1)
                        : [...data!.locks, index + 1],
                    })
                  }
                >
                  {lock ? <Lock /> : <LockOpen />}
                  {lock ? 'Locked' : 'Lock'}
                </button>
              )}
            </div>
            <h2>{shots[index]}</h2>
            {short && s.beat && <p className="beat">{s.beat}</p>}
            <div className="line">
              <Sparkles /> Director’s note
            </div>
            <div className="composer">
              <textarea
                aria-label="Director’s note"
                disabled={readonly || lock}
                value={note}
                onChange={(e) => write(e.target.value)}
                maxLength={4000}
                onFocus={() => play(false)}
                placeholder={
                  archived
                    ? 'Previous takes are read-only.'
                    : lock
                      ? 'Unlock to edit'
                      : short
                        ? 'Add a second of silence. Make the signal glow amber.'
                        : index === 2 && take.asset.assembly
                          ? 'Hold the glass apart half a second longer. Change the rim light to ice blue.'
                          : 'Describe a change to this shot…'
                }
              />
              <div>
                <span>Qwen4 · local</span>
                <button
                  className="accent"
                  disabled={readonly || lock || !note.trim()}
                  onClick={() => revise()}
                  aria-label="Revise shot"
                >
                  <ArrowUp />
                </button>
              </div>
            </div>
            <div className="line">
              <SlidersHorizontal /> Inspector
            </div>
            <fieldset onFocus={() => play(false)} disabled={readonly || lock}>
              {(['move', 'focus', 'finish'] as const).map(
                (k, i) =>
                  (k === 'move' || (!short && index !== 0 && (k !== 'finish' || take.asset.assembly))) && (
                    <label key={k}>
                      {['Movement', 'Focus', 'Finish'][i]}
                      <select
                        aria-label={k}
                        value={manual[k]}
                        onChange={(e) => adjust({ ...draft, [k]: e.target.value })}
                      >
                        {[
                          short
                            ? ['orbit', 'dolly', 'track', 'static']
                            : index === 0
                              ? ['dolly', 'track']
                              : index === 1
                                ? ['orbit', 'dolly', 'track']
                                : ['orbit', 'dolly', 'track', 'static'],
                          ['front', 'barrel', 'pull'],
                          ['graphite', 'silver', 'bronze'],
                        ][i].map((v) => (
                          <option key={v}>{v}</option>
                        ))}
                      </select>
                    </label>
                  ),
              )}
              {(
                [
                  'lens',
                  'power',
                  ...(index !== 0 || short ? ['angle'] : []),
                  ...(short
                    ? ['seconds']
                    : index === 2 && take.asset.assembly
                      ? ['hold', 'travel']
                      : index === 0
                        ? ['reveal']
                        : []),
                ] as ('lens' | 'power' | 'angle' | 'hold' | 'travel' | 'reveal' | 'seconds')[]
              ).map((k) => {
                const [min, max, step, unit, title] = {
                  lens: [short ? 28 : 36, short ? 85 : 105, 1, ' mm', 'Lens'],
                  seconds: [3, 12, 1, ' s', 'Duration'],
                  power: [0.35, 2.5, 0.05, '×', 'Intensity'],
                  angle: [-45, 45, 1, '°', 'Angle'],
                  hold: [6, 60, 2, ' f', 'Hold'],
                  travel: [0.3, 1, 0.05, '×', 'Separation'],
                  reveal: [6, 54, 1, ' f', 'Reveal'],
                }[k]
                return (
                  <label key={k}>
                    {title}
                    <input
                      aria-label={String(title)}
                      type="range"
                      min={min}
                      max={max}
                      step={step}
                      value={manual[k]}
                      onChange={(e) => adjust({ ...draft, [k]: +e.target.value })}
                    />
                    <span>
                      {manual[k]}
                      {unit}
                    </span>
                  </label>
                )
              })}
              {(['rim', 'key', 'backdrop'] as const).map(
                (k) =>
                  (short || k !== 'backdrop' || index !== 0) && (
                    <label key={k}>
                      {short
                        ? { key: 'Moonlight', rim: 'Signal', backdrop: 'Sky' }[k]
                        : k === 'key'
                          ? 'Key light'
                          : k === 'rim'
                            ? 'Rim light'
                            : 'Backdrop'}
                      <span>{manual[k]}</span>
                      <input
                        type="color"
                        aria-label={k}
                        value={manual[k]}
                        onChange={(e) => adjust({ ...draft, [k]: e.target.value })}
                      />
                    </label>
                  ),
              )}
              {index === 3 && (
                <label>
                  Title
                  <input
                    type="text"
                    maxLength={short ? 32 : 24}
                    value={manual.title ?? ''}
                    onChange={(e) => adjust({ ...draft, title: e.target.value })}
                  />
                </label>
              )}
              {invalidTitle && <p role="alert">Use letters, numbers, spaces, dots, +, / or -.</p>}
              {Object.keys(changes).length > 0 && (
                <div className="actions">
                  <button onClick={() => adjust({})}>Reset</button>
                  <button className="accent" disabled={invalidTitle} onClick={() => revise(changes)}>
                    Apply to shot
                  </button>
                </div>
              )}
            </fieldset>
            <details>
              <summary>Take notes</summary>
              {take.note}
            </details>
          </aside>
        </main>
      ) : initializing ? (
        <div className="empty" role="status">
          Loading takes…
        </div>
      ) : (
        <div className="empty">
          <Aperture size={48} />
          <h1>{busy ? 'Developing your first cut' : 'Direct a short film or product spot'}</h1>
          <p>
            {busy
              ? 'The review timeline will open when this job finishes.'
              : 'Four scenes with editable lighting, motion and cameras in Blender.'}
          </p>
          {!busy && data && (
            <div className="actions">
              <button onClick={() => post('start', { action: 'sample', asset: 'signal', quality: 'board' })}>
                <RadioTower /> Try Last Signal
              </button>
              <button onClick={() => post('start', { action: 'sample', asset: 'umbra', quality: 'board' })}>
                <Box />
                Try First Light
              </button>
              <button className="accent" onClick={startNew}>
                <Film />
                New film
              </button>
            </div>
          )}
        </div>
      )}
      <footer>
        <Gpu />
        {data?.metrics.device || 'Local workstation'}{' '}
        {data?.metrics.gpu != null && ' · ' + data.metrics.gpu + '% GPU'}
        <div className="spacer" />
        {data?.metrics.total && data.metrics.available + ' GiB available / ' + data.metrics.total + ' GiB'}
      </footer>
      {modal && (
        <div className="shade">
          <div className="dialog" role="dialog" aria-modal="true" aria-label="New film">
            <div className="title">
              <h2>New film</h2>
              <button onClick={() => open(false)} aria-label="Close">
                <X />
              </button>
            </div>
            <div className="modes" aria-label="Film type">
              <button aria-pressed={asset === 'signal'} onClick={() => selectAsset('signal')}>
                <Clapperboard />
                <strong>Short film</strong>
                <small>Last Signal · Sci-fi</small>
              </button>
              <button aria-pressed={asset !== 'signal'} onClick={() => selectAsset('umbra')}>
                <Box />
                <strong>Product film</strong>
                <small>First Light · 12s</small>
              </button>
            </div>
            {asset === 'signal' ? (
              <div className="storyline">
                <p>A night at a remote observatory. Direct each scene for 3–12 seconds.</p>
                <div>
                  {SHORT_BEATS.map((beat, i) => (
                    <span key={beat}>
                      <small>{fmt(i + 1)}</small>
                      {beat}
                    </span>
                  ))}
                </div>
              </div>
            ) : (
              <>
                <label>
                  Product
                  <select value={asset} onChange={(e) => selectAsset(e.target.value)}>
                    {data?.assets
                      .filter((a) => a !== 'signal')
                      .map((a) => (
                        <option value={a} key={a}>
                          {a === 'umbra' ? 'UMBRA 50 · cinema lens' : a}
                        </option>
                      ))}
                  </select>
                </label>
                <p>Embedded GLBs in the assets folder use an orbit in place of disassembly.</p>
              </>
            )}
            <div className="brief-label">
              Creative brief <span>Qwen4 · local</span>
            </div>
            <textarea
              autoFocus
              maxLength={4000}
              value={brief}
              onChange={(e) => describe(e.target.value)}
              aria-label="Creative brief"
            />
            {error && <p role="alert">{error}</p>}
            {data?.locks.length ? (
              <p role="alert">Unlock all shots in the latest take before starting a new film.</p>
            ) : null}
            <div className="actions">
              {['signal', 'umbra'].includes(asset) && (
                <button
                  disabled={busy || !!data?.locks.length}
                  onClick={() => post('start', { action: 'sample', asset, quality: 'board' })}
                  title="Build a storyboard from the bundled controls"
                >
                  Try sample
                </button>
              )}
              {(['board', 'preview'] as const).map((q) => (
                <button
                  disabled={busy || !brief.trim() || !!data?.locks.length}
                  className={q === 'preview' ? 'accent' : ''}
                  key={q}
                  onClick={() => post('start', { action: 'create', note: brief, asset, quality: q })}
                >
                  {q === 'preview' && <Check />}
                  {q === 'board' ? 'Storyboard' : 'Generate film'}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
