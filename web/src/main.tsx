import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Aperture,
  Clapperboard,
  LayoutGrid,
  Clock3,
  Video,
  ArrowRight,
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
import { Production, Wave, type Actor, type Direction } from './Production'
import { Art, type Direction as ArtDirection } from './Art'
import { Research, References, type Packet } from './Research'
import './style.css'

type Shot = Direction & {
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
  chapter?: string
  location?: string
  subject?: string
  action?: string
  time?: string
  framing?: string
  timing?: string
  placement?: string
  sound?: string
  performer?: string
  gesture?: string
  stand_in?: string
}
type Output = {
  id: string
  quality: string
  seconds: number
  reused: number
  backend: string
  storyboardPdf?: boolean
  waveform?: boolean
  production?: boolean
  subtitles?: boolean
  inspection?: { issues: number; corrections: number }
}
const styles = {
  original: 'Original',
  natural: 'Natural light',
  noir: 'Noir',
  neon: 'Neon',
  paper: 'Paper cut',
}
type FilmStyle = keyof typeof styles
type PlanStyle = FilmStyle | 'auto'
type Treatment = {
  title: string
  story: string
  throughline: string
  continuity: string
  visual: string
  sound: string
  look: FilmStyle
  cast: Actor[]
}
function StylePicker({
  value,
  onChange,
  auto,
}: {
  value: PlanStyle
  onChange: (style: FilmStyle) => void
  auto?: () => void
}) {
  return (
    <div className={'style-picker' + (auto ? ' withAuto' : '')} role="group" aria-label="Visual style">
      {auto && (
        <button aria-pressed={value === 'auto'} onClick={auto} title="Match the preview look to the story">
          <span className="autoLook">
            <Sparkles size={18} />
          </span>
          Auto
        </button>
      )}
      {(Object.keys(styles) as FilmStyle[]).map((id) => (
        <button key={id} aria-pressed={id === value} onClick={() => onChange(id)}>
          <span className={'swatch ' + id} aria-hidden="true">
            {id === value && <Check />}
          </span>
          {styles[id]}
        </button>
      ))}
    </div>
  )
}
type Take = {
  direction?: ArtDirection
  substitutions?: string[]
  treatment?: Treatment
  research?: Packet
  style?: FilmStyle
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
  examples?: { key: string; title: string }[]
  takes: Take[]
  locks: number[]
  assets: string[]
  defaultBrief: string
  shortBrief?: string
  filmBrief?: string
  metrics: { device: string; gpu: number; available: number; total: number }
  job: { id: string; state: string; error: string; phase: string; done: number; total: number } | null
}
const FILM_BRIEF =
  'THE LAST BEACON. The last light in a drowned city is no bigger than a seed. A courier drone carries it across the mountains and through a forest to the coast. A sailboat is drifting toward the rocks. The drone gives up its light to wake the lighthouse. As the boat turns, the first light of dawn answers the beam. Follow the drone left to right, cutting between vast landscapes and intimate views of its amber pulse. End on a quiet wide shot with the title.'
const locations = ['city', 'mountains', 'forest', 'coast', 'desert', 'space', 'studio']
const subjects = ['drone', 'ship', 'planet', 'beacon', 'tree', 'cabin', 'none']
function filmTitle(t: Take) {
  return [...t.shots].reverse().find((s) => s.title?.trim())?.title || t.shots[0]?.chapter || 'Untitled film'
}
function clock(seconds: number) {
  return fmt(Math.floor(seconds / 60)) + ':' + fmt(Math.floor(seconds % 60))
}
const SHORT_BRIEF =
  'Last Signal. At midnight, a silent observatory waits under an indigo sky. A warm pulse flickers across the console. The dish turns toward the source. The stars answer. Use slow camera moves and hold the final image. Total duration 30 seconds.'
const SHORT_BEATS = ['Observatory', 'Transmission', 'Alignment', 'Response']
function timeline(t?: Take) {
  if (!t || !['signal', 'film'].includes(t.asset.name)) return [0, 72, 120, 216, 288]
  const boundaries = [0]
  for (const shot of t.shots) boundaries.push(boundaries.at(-1)! + (shot.seconds ?? 5) * 24)
  return boundaries
}
function shotIndex(at: number, cuts: number[]) {
  const i = cuts.findIndex((end) => end > at)
  return i < 0 ? cuts.length - 2 : Math.max(0, i - 1)
}
// Align comparison by progress within each scene, even when its duration changed.
function mapFrame(at: number, from: number[], to: number[]) {
  if (from.length !== to.length) return 0
  const i = shotIndex(at, from)
  const fraction = (at - from[i]) / (from[i + 1] - from[i] - 1)
  return to[i] + Math.round(fraction * (to[i + 1] - to[i] - 1))
}
const fmt = (v: number) => String(v).padStart(2, '0')
function output(t?: Take) {
  return (
    t &&
    (t.outputs.final ||
      t.outputs.preview ||
      t.outputs.draft ||
      t.outputs.animatic ||
      t.outputs.board ||
      t.outputs.project)
  )
}
function movie(o?: Output) {
  return o && ['preview', 'final', 'draft', 'animatic'].includes(o.quality)
}
function media(o: Output, name: string) {
  return '/media/' + o.id + '/' + name
}
function App() {
  const [selection, setSelection] = useState<Packet>()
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
    [asset, pick] = useState('film'),
    [runtime, setRuntime] = useState('180'),
    [direction, setDirection] = useState<ArtDirection>(),
    [relook, setRelook] = useState<ArtDirection>(),
    [style, setStyle] = useState<PlanStyle>('auto'),
    [storyDraft, setStoryDraft] = useState<string | null>(null),
    [writing, setWriting] = useState(false),
    [restyle, setRestyle] = useState<FilmStyle | null>(null),
    [boardMode, viewBoard] = useState(true),
    [confirmQuality, confirmRender] = useState(''),
    [saving, save] = useState(false),
    [menu, showMenu] = useState(false)
  const [refId, refChoice] = useState(''),
    [drafts, setDrafts] = useState<Record<number, Partial<Shot>>>({}),
    [dismissed, dismiss] = useState('')
  const video = useRef<HTMLVideoElement>(null),
    reference = useRef<HTMLVideoElement>(null),
    menuRoot = useRef<HTMLDivElement>(null)
  const [framesOnly, setFramesOnly] = useState(false)
  const timelineRef = useRef<HTMLDivElement>(null)
  const inspector = useRef<HTMLElement>(null)
  const firstVisit = useRef(true)
  const seconds = Number(runtime),
    validRuntime = Number.isInteger(seconds) && seconds >= 6 && seconds <= 300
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
  const cast = take?.treatment?.cast || []
  const roles = cast.length > 1 ? ['lead', 'partner', 'pair'] : cast.length ? ['lead'] : []
  const currentStyle = take?.style || 'original'
  const film = take?.asset.name === 'film'
  const short = take?.asset.name === 'signal' || film
  const shots = film
    ? take.shots.map((s, i) =>
        s.location ? s.location[0].toUpperCase() + s.location.slice(1) : 'Shot ' + fmt(i + 1),
      )
    : short
      ? (take.asset.parts ?? SHORT_BEATS)
      : ['First light', 'Match cut', take?.asset.assembly ? 'Assembly' : 'Orbit', 'Hero']
  const showBoard = film && boardMode && !compare && out?.quality !== 'project'
  const chapters: { name: string; first: number }[] = []
  if (film)
    take.shots.forEach((s, i) => {
      const name = s.chapter || 'Story'
      if (name !== chapters.at(-1)?.name) chapters.push({ name, first: i })
    })
  const history = new Map(all.map((t) => [t.id, t]))
  let original = take
  for (let n = 0; n < all.length && original?.base && history.has(original.base); n++)
    original = history.get(original.base)
  const cuts = timeline(take)
  const total = cuts.at(-1)!,
    endFrame = total - 1
  const frame = Math.min(position, endFrame)
  const still = short ? shots.map((_, i) => Math.round((cuts[i] + cuts[i + 1] - 1) / 2)) : [71, 72, 167, 285]
  const filename = film
    ? filmTitle(take).replace(/[^a-zA-Z0-9_-]+/g, '-')
    : short
      ? 'Last-Signal'
      : 'First-Light'
  const candidates = all.filter(
    (t) =>
      t !== take &&
      t.shots.length === take?.shots.length &&
      t.asset.name === take?.asset.name &&
      output(t)?.quality !== 'project',
  )
  const previous =
      candidates.find((t) => t.id === refId) ||
      candidates.find((t) => t.id === take?.base) ||
      candidates.at(-1),
    other = output(previous)
  const referenceCuts = timeline(previous)
  const referenceFrame = mapFrame(frame, cuts, referenceCuts)
  const isSplit = !!(compare && other && other.quality !== 'project' && out?.quality !== 'project')
  const busy = data?.job?.state === 'running' || saving || writing,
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
  const pendingShots =
    take?.shots.flatMap((shot, i) =>
      notes[i]?.trim() ||
      Object.entries(drafts[i] || {}).some(([key, value]) => shot[key as keyof Shot] !== value)
        ? [fmt(i + 1)]
        : [],
    ) || []
  const canPlay = !showBoard && movie(out) && (!isSplit || movie(other))
  const manual = { ...s, ...draft } as Shot
  const invalidTitle =
    !film && !!draft.title && !(short ? /^[A-Za-z0-9 .+/'!?-]*$/ : /^[A-Za-z0-9 .+/-]*$/).test(draft.title)
  const initializing = !data && !error
  const thumb = (o: Output, i: number) => media(o, 'shot-' + (i + 1) + '.jpg')
  function showScene(i: number) {
    scrub(still[i])
    viewBoard(false)
    window.scrollTo({ top: 0 })
    inspector.current?.scrollTo({ top: 0 })
  }
  useEffect(() => {
    if (!data || !firstVisit.current) return
    firstVisit.current = false
    if (!data.takes.some((t) => t.asset.name === 'film') && !busy) startNew()
  }, [data])
  useEffect(() => {
    const strip = timelineRef.current
    if (!strip || !film || showBoard) return
    const target = strip.querySelector<HTMLElement>('.clips button[aria-pressed="true"]')
    if (!target) return
    const rect = target.getBoundingClientRect(),
      box = strip.getBoundingClientRect()
    if (rect.left < box.left || rect.right > box.right)
      strip.scrollLeft += rect.left - box.left + (rect.width - box.width) / 2
  }, [index, showBoard, film, take?.id])
  const priorTake = useRef<Take | undefined>(undefined)
  function scrub(n: number) {
    if (!canPlay) n = still[shotIndex(n, cuts)]
    play(false)
    seek(Math.max(0, Math.min(endFrame, n)))
  }
  useEffect(() => {
    const old = priorTake.current
    if (take) {
      if (old && old.asset.name === take.asset.name && old.shots.length === take.shots.length)
        seek((f) => mapFrame(Math.min(f, timeline(old).at(-1)! - 1), timeline(old), cuts))
      else seek(film ? still[0] : still[2])
      split(false)
      confirmRender('')
      setRestyle(null)
      if (!take.base || take.asset.name !== old?.asset.name || take.style !== old?.style)
        viewBoard(film && !movie(out))
      priorTake.current = take
    }
    setDrafts({})
    setNotes({})
  }, [take?.id])
  useEffect(() => {
    if (movie(out)) viewBoard(false)
  }, [out?.id])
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
            const speed = Math.max(
              0.25,
              Math.min(4, (referenceCuts[shot + 1] - referenceCuts[shot]) / (cuts[shot + 1] - cuts[shot])),
            )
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
        confirmRender('')
        setRestyle(null)
        open(false)
        return
      }
      if (
        !canPlay ||
        modal ||
        confirmQuality ||
        restyle ||
        (e.target as HTMLElement).closest('input,textarea,select,button')
      )
        return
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
      if (path === 'start' || path === 'example') {
        window.scrollTo({ top: 0 })
        open(false)
        setRestyle(null)
        confirmRender('')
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
    if (film) {
      play(false)
      showMenu(false)
      confirmRender(quality)
      err('')
      return
    }
    post('start', { action: 'render', base: take?.id, quality })
  }
  function revise(controls?: Partial<Shot>) {
    post('start', {
      action: 'revise',
      base: take?.id,
      shot: index + 1,
      note: controls ? 'Inspector adjustment' : note,
      controls,
      quality: film ? 'board' : 'preview',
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
        (name === 'film'
          ? ''
          : name === 'signal'
            ? (data?.shortBrief ?? SHORT_BRIEF)
            : name === 'umbra'
              ? data?.defaultBrief || ''
              : 'Start with a solar eclipse. Match the rim to the product, then orbit slowly around its silhouette and finish on a clean hero shot.'),
    )
  }
  const draftRequest = useRef(0)
  async function writeStory() {
    const request = ++draftRequest.current
    setWriting(true)
    err('')
    try {
      const response = await fetch('/api/write', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          research_id: selection?.research_id,
          idea: selection?.selected,
          note:
            brief.trim() ||
            (selection
              ? 'Develop the selected idea.'
              : 'Invent an original short story. Choose a fresh subject and setting.'),
          seconds,
          direction,
          style,
        }),
      })
      const result = await response.json()
      if (!response.ok) throw Error(result.error)
      if (request === draftRequest.current) setStoryDraft(result.treatment.story)
    } catch (e) {
      if (request === draftRequest.current) err(String(e))
    } finally {
      if (request === draftRequest.current) setWriting(false)
    }
  }
  const startNew = () => {
    ++draftRequest.current
    setWriting(false)
    play(false)
    prompts.current = {}
    pick('film')
    setRuntime('180')
    setStyle('auto')
    describe('')
    setStoryDraft(null)
    setSelection(undefined)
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
          {film
            ? filmTitle(take)
            : short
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
                    Film ·{' '}
                    {out.quality === 'final'
                      ? '1080p'
                      : out.quality === 'animatic'
                        ? '288p animatic'
                        : out.quality === 'draft'
                          ? '288p'
                          : '432p'}
                  </a>
                )}
                <a href={media(out, 'First-Light.wav')} download={filename + '.wav'}>
                  Soundtrack · WAV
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
                {out.production && (
                  <>
                    <a href={media(out, 'production.json')} download={filename + '-production.json'}>
                      Production bible
                    </a>
                    <a href={media(out, 'review.json')} download={filename + '-inspection.json'}>
                      Quality report
                    </a>
                    {out.subtitles && (
                      <a href={media(out, 'dialogue.srt')} download={filename + '.srt'}>
                        Subtitles · SRT
                      </a>
                    )}
                  </>
                )}
                {film && (
                  <>
                    <button disabled={readonly} onClick={() => render('animatic')}>
                      Render quick animatic
                    </button>
                    <button disabled={readonly} onClick={() => render('draft')}>
                      Render 288p · 24 fps
                    </button>
                    <button disabled={readonly} onClick={() => render('preview')}>
                      Render 432p preview
                    </button>
                  </>
                )}
                {film && out.storyboardPdf && (
                  <a href={media(out, 'storyboard.pdf')} download={filename + '-storyboard.pdf'}>
                    Storyboard · PDF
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
      {(error || jobError) && !modal && !restyle && (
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
                    {t.asset.name === 'film'
                      ? ' · ' + filmTitle(t)
                      : t.asset.name === 'signal'
                        ? ' · Observatory'
                        : ''}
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
                  viewBoard(false)
                  split(!compare)
                }}
              >
                <Columns2 /> Compare
              </button>
            </div>
            {film && (
              <div className="boardTop">
                <div>
                  <button
                    disabled={out.quality === 'project'}
                    aria-pressed={showBoard}
                    onClick={() => {
                      play(false)
                      split(false)
                      viewBoard(true)
                    }}
                  >
                    <LayoutGrid />
                    Storyboard
                  </button>
                  <button aria-pressed={!showBoard} onClick={() => viewBoard(false)}>
                    <Video />
                    {movie(out) ? 'Playback' : 'Shot view'}
                  </button>
                </div>
                <button
                  className="styleTrigger"
                  disabled={readonly || !!data?.locks.length}
                  title={
                    archived
                      ? 'Previous takes are read-only'
                      : data?.locks.length
                        ? 'Unlock all shots before restyling'
                        : 'Restyle every shot without changing the plan'
                  }
                  onClick={() => {
                    play(false)
                    err('')
                    setRelook(take.direction)
                    setRestyle(currentStyle)
                  }}
                >
                  <span className={'swatch ' + currentStyle} aria-hidden="true" />
                  Style · {take.direction?.title || styles[currentStyle]}
                </button>
                {!archived && (
                  <button
                    className="accent"
                    disabled={readonly}
                    onClick={() => render(movie(out) && out.quality !== 'animatic' ? 'final' : 'preview')}
                  >
                    <Check />
                    {movie(out) && out.quality !== 'animatic' ? 'Render master' : 'Approve & render'}
                  </button>
                )}
              </div>
            )}
            {showBoard ? (
              <div className="storyBoard">
                <div className="overview">
                  <div className="meta">
                    {chapters.length} {chapters.length === 1 ? 'chapter' : 'chapters'} · {shots.length}{' '}
                    {shots.length === 1 ? 'shot' : 'shots'} · {clock(total / 24)}
                  </div>
                  <h1>{filmTitle(take)}</h1>
                  {take.treatment && (
                    <>
                      {take.direction && (
                        <details className="treatment">
                          <summary>Art direction · {take.direction.title}</summary>
                          <p>{take.direction.reason || take.direction.brief}</p>
                          {take.substitutions?.map((w, i) => <p key={i}>{w}</p>)}
                        </details>
                      )}
                      {take.research && <References packet={take.research} />}
                      <p className="storyProse">{take.treatment.story}</p>
                      <details className="treatment">
                        <summary>Story direction and continuity</summary>
                        {(['throughline', 'continuity', 'visual', 'sound'] as const).map((key) => (
                          <p key={key}>
                            <strong>{key === 'visual' ? 'Art direction' : key}</strong>
                            {take.treatment![key]}
                          </p>
                        ))}
                        {cast.length > 0 && (
                          <p>
                            <strong>Blocking cast</strong>
                            {cast.map((a) => a.name).join(' · ')}
                          </p>
                        )}
                        <p>
                          The board uses available sets and figures. Detailed acting and dialogue are written
                          directions.
                        </p>
                        <a href={media(out, 'story.txt')} download>
                          Download story and shot list
                        </a>
                      </details>
                    </>
                  )}
                  <details open={!take.treatment}>
                    <summary>Creative brief</summary>
                    <p>{original?.note || take.note}</p>
                  </details>
                  {chapters.length > 1 && (
                    <nav aria-label="Chapters">
                      {chapters.map(({ first, name }, j) => (
                        <a key={first} href={'#chapter-' + first}>
                          {name.replace(/^\d+\s*\/\s*/, '')}
                        </a>
                      ))}
                    </nav>
                  )}
                </div>
                {chapters.map(({ first, name }, j) => (
                  <section key={first} id={'chapter-' + first}>
                    <h3>
                      <small>{fmt(j + 1)}</small>
                      {name.replace(/^\d+\s*\/\s*/, '')}
                      <time>{clock(cuts[first] / 24)}</time>
                    </h3>
                    <div className="tiles">
                      {take.shots.slice(first, chapters[j + 1]?.first).map((scene, k) => {
                        const i = k + first
                        return (
                          <button
                            key={i}
                            onClick={() => showScene(i)}
                            aria-pressed={index === i}
                            aria-label={'Review shot ' + (i + 1) + ' ' + shots[i]}
                          >
                            <div>
                              <img loading="lazy" src={thumb(out, i)} alt="" />
                              <span>
                                {fmt(i + 1)} {!archived && data?.locks.includes(i + 1) && <Lock />}
                              </span>
                              <time>{scene.seconds}s</time>
                            </div>
                            <strong>
                              {shots[i]}{' '}
                              <small>
                                {scene.framing} · {scene.move}
                              </small>
                            </strong>
                            <p>{scene.beat}</p>
                            {scene.stand_in && (
                              <small className="missing">Preview limitation · {scene.stand_in}</small>
                            )}
                          </button>
                        )
                      })}
                    </div>
                  </section>
                ))}
              </div>
            ) : (
              <>
                <div className={'monitor ' + (isSplit ? 'dual' : '')}>
                  {isSplit && previous && other && viewer(other, previous)}
                  {viewer(out, take)}
                </div>
                <div className="transport">
                  <div className="time">
                    <strong>
                      {film ? clock(frame / 24) : fmt(Math.floor(frame / 24))}:{fmt(frame % 24)}
                    </strong>{' '}
                    / {film ? clock(total / 24) : fmt(total / 24) + ':00'}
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
                    ) : isSplit || archived || film ? (
                      <span className="time">Stills</span>
                    ) : (
                      <button disabled={readonly} onClick={() => render('preview')}>
                        Render preview
                      </button>
                    )}
                    <button
                      aria-label="Next shot"
                      disabled={index === shots.length - 1}
                      onClick={() => scrub(still[Math.min(shots.length - 1, index + 1)])}
                    >
                      <ChevronRight />
                    </button>
                  </div>
                  <span className="time">F {String(frame + 1).padStart(3, '0')}</span>
                </div>
                <div ref={timelineRef} className={film ? 'filmstrip' : ''}>
                  <div
                    className="track"
                    style={film ? { minWidth: Math.max(420, (total / 24) * 30) } : undefined}
                  >
                    {film && (
                      <div className="chapters">
                        {chapters.map(({ name, first }, j) => (
                          <button
                            key={first}
                            onClick={() => scrub(still[first])}
                            title={name}
                            style={{
                              left: (100 * cuts[first]) / total + '%',
                              width:
                                (100 * (cuts[chapters[j + 1]?.first ?? shots.length] - cuts[first])) / total +
                                '%',
                            }}
                          >
                            {name.replace(/^\d+\s*\/\s*/, '')}
                          </button>
                        ))}
                      </div>
                    )}
                    <div className="ruler">
                      {cuts.map((c) => (
                        <span key={c} style={{ left: (c / total) * 100 + '%' }}>
                          {film ? clock(c / 24) : fmt(c / 24) + 's'}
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
                          key={i}
                          aria-label={film ? 'Shot ' + (i + 1) + ' ' + n : n}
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
                    {out.waveform && <Wave id={out.id} />}
                    <i className="needle" style={{ left: (frame / endFrame) * 100 + '%' }} />
                  </div>
                </div>
              </>
            )}
            <div className="credit">
              <span>
                {take.stats
                  ? take.stats.model + ' · ' + take.stats.seconds + 's'
                  : take.origin + ' · manual'}{' '}
              </span>
              <span>
                {out.inspection && (
                  <>
                    {out.inspection.corrections} fixes · {out.inspection.issues} review notes ·{' '}
                  </>
                )}
                {out.backend} · {out.seconds}s · {out.reused} cached frames
              </span>
            </div>
          </div>
          <aside ref={inspector}>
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
            {film && (
              <small className="sceneInfo">
                {s.chapter} · {s.seconds}s · {s.time}
              </small>
            )}
            {showBoard && (
              <button className="inspect" onClick={() => showScene(index)}>
                Inspect shot {fmt(index + 1)} <ArrowRight />
              </button>
            )}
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
                      : film
                        ? 'Move in close. Change the light to dusk and hold for eight seconds.'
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
            {film && take.treatment && (
              <Production
                key={take.id}
                id={out.id}
                hasBook={!!out.production}
                cast={cast}
                index={index}
                shot={manual}
                durations={take.shots.map((v) => v.seconds!)}
                disabled={readonly}
                locked={!!lock}
                wholeLocked={!!data?.locks.length || pendingShots.length > 0}
                patch={(d) => adjust({ ...draft, ...d })}
                edit={(controls) =>
                  post('start', { action: 'edit', controls, base: take.id, quality: 'board' })
                }
              />
            )}
            <fieldset onFocus={() => play(false)} disabled={readonly || lock}>
              {film && (
                <>
                  {(['chapter', 'beat'] as const).map((field) => (
                    <label key={field} className="beatInput">
                      {field === 'chapter' ? 'Chapter' : 'Story beat'}
                      {field === 'beat' ? (
                        <textarea
                          maxLength={200}
                          value={manual.beat}
                          onChange={(e) => adjust({ ...draft, beat: e.target.value.replace(/[\n\r]/g, ' ') })}
                        />
                      ) : (
                        <input
                          type="text"
                          maxLength={64}
                          value={manual.chapter}
                          onChange={(e) => adjust({ ...draft, chapter: e.target.value })}
                        />
                      )}
                    </label>
                  ))}
                  {(
                    [
                      'location',
                      'subject',
                      'action',
                      'time',
                      'framing',
                      'placement',
                      'timing',
                      'sound',
                      'performer',
                      'gesture',
                    ] as const
                  ).map((field) => {
                    const options = {
                      location: locations,
                      placement: ['center', 'left', 'right'],
                      timing: ['even', 'early', 'late'],
                      sound: ['score', 'ambience', 'silence'],
                      performer: ['lead', 'partner', 'both'],
                      gesture: ['rest', 'turn', 'reach', 'nod'],
                      subject: [
                        ...roles,
                        ...subjects,
                        ...(data?.assets.filter((a) => a.endsWith('.glb')) || []),
                      ],
                      action: ['idle', 'travel', 'arrive', 'depart', 'rise', 'pulse'],
                      time: ['dawn', 'day', 'dusk', 'night'],
                      framing: ['wide', 'medium', 'close'],
                    }[field]
                    if (field === 'performer' && manual.subject !== 'pair') return null
                    if (field === 'gesture' && !roles.includes(manual.subject || '')) return null
                    return (
                      <label key={field}>
                        {field[0].toUpperCase() + field.slice(1)}
                        <select
                          value={manual[field] ?? options[0]}
                          onChange={(e) => adjust({ ...draft, [field]: e.target.value })}
                        >
                          {options.map((value) => (
                            <option key={value} value={value}>
                              {value === 'lead'
                                ? cast[0]?.name
                                : value === 'partner'
                                  ? cast[1]?.name
                                  : value === 'pair'
                                    ? 'Both figures'
                                    : value}
                            </option>
                          ))}
                        </select>
                      </label>
                    )
                  })}
                </>
              )}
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
                          film
                            ? ['dolly', 'track', 'orbit', 'static', 'crane']
                            : short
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
                  seconds: [
                    film ? Math.max(2, 6 - total / 24 + s.seconds!) : 3,
                    film ? Math.min(15, 300 - total / 24 + s.seconds!) : 12,
                    1,
                    ' s',
                    'Duration',
                  ],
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
                      {film
                        ? { key: 'Key light', rim: 'Rim light', backdrop: 'Sky' }[k]
                        : short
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
              {(film || index === 3) && (
                <label>
                  Title
                  <input
                    type="text"
                    maxLength={film ? 28 : short ? 32 : 24}
                    value={manual.title ?? ''}
                    onChange={(e) => adjust({ ...draft, title: e.target.value })}
                  />
                </label>
              )}
              {invalidTitle && <p role="alert">Use letters, numbers, spaces, dots, +, / or -.</p>}
              {Object.keys(changes).length > 0 && (
                <div className="actions">
                  <button onClick={() => adjust({})}>Reset</button>
                  <button
                    className="accent"
                    disabled={invalidTitle || !!(film && (!manual.beat?.trim() || !manual.chapter?.trim()))}
                    onClick={() => revise(changes)}
                  >
                    {film ? 'Update storyboard' : 'Apply to shot'}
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
          <h1>{busy ? 'Developing your first cut' : 'What happens in your film?'}</h1>
          <p>
            {busy
              ? 'The review timeline will open when this job finishes.'
              : 'Turn a brief into an editable storyboard. Review every shot before rendering.'}
          </p>
          {!busy && data && (
            <div className="actions">
              <button
                onClick={() =>
                  post('start', {
                    action: 'sample',
                    asset: 'film',
                    style: style === 'auto' ? 'original' : style,
                    seconds: 180,
                    note: data.filmBrief || FILM_BRIEF,
                    quality: 'board',
                  })
                }
              >
                <LayoutGrid /> Sample storyboard
              </button>
              <button className="accent" onClick={startNew}>
                <Film />
                Plan storyboard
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
      {restyle && film && take && (
        <div className="shade">
          <div className="dialog" role="dialog" aria-modal="true" aria-label="Restyle film">
            <div className="title">
              <h2>Restyle film</h2>
              <button aria-label="Close" onClick={() => setRestyle(null)}>
                <X />
              </button>
            </div>
            <p>
              Create a new storyboard with the same {shots.length === 1 ? 'shot' : shots.length + ' shots'}{' '}
              and timing. The {take.direction?.title || styles[currentStyle]} take stays available for
              comparison.
            </p>
            {take.treatment && (
              <Art story={take.treatment.story} value={relook} set={setRelook} base={take.id} />
            )}
            {!relook && <StylePicker value={restyle} onChange={setRestyle} />}
            {error && <p role="alert">{error}</p>}
            {!!data?.locks.length && <p role="alert">Unlock all shots before restyling.</p>}
            <div className="actions">
              <button onClick={() => setRestyle(null)}>Cancel</button>
              <button
                className="accent"
                disabled={
                  readonly || !!data?.locks.length || (!relook && !take.direction && currentStyle === restyle)
                }
                onClick={() =>
                  post('start', {
                    action: 'restyle',
                    base: take.id,
                    style: restyle,
                    direction: relook,
                    quality: 'board',
                  })
                }
              >
                Restyle storyboard <ArrowRight />
              </button>
            </div>
          </div>
        </div>
      )}
      {confirmQuality && take && (
        <div className="shade">
          <div className="dialog" role="dialog" aria-modal="true" aria-label="Approve storyboard">
            <div className="title">
              <h2>Approve storyboard?</h2>
              <button aria-label="Close" onClick={() => confirmRender('')}>
                <X />
              </button>
            </div>
            {confirmQuality === 'animatic' && (
              <p>
                Quick animatic · 512 × 288. Six poses per second held on the 24 fps timeline. Sound and timing
                keep their full duration.
              </p>
            )}
            <p>
              Render {shots.length} saved {shots.length === 1 ? 'shot' : 'shots'} at 24 fps for a total of{' '}
              {clock(total / 24)}. This {confirmQuality === 'final' ? '1080p master' : 'preview'} contains{' '}
              {total.toLocaleString()} frames and may take a while.
            </p>
            {pendingShots.length > 0 && (
              <p role="alert">
                Unsubmitted notes or changes in shot {pendingShots.join(', ')} won’t appear in this render.
              </p>
            )}
            {error && <p role="alert">{error}</p>}
            <div className="actions">
              <button onClick={() => confirmRender('')}>Keep reviewing</button>
              <button
                className="accent"
                disabled={readonly}
                onClick={() => post('start', { action: 'render', base: take.id, quality: confirmQuality })}
              >
                <Video />
                Start render
              </button>
            </div>
          </div>
        </div>
      )}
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
              <button aria-pressed={asset === 'film'} onClick={() => selectAsset('film')}>
                <Clapperboard />
                <strong>Story</strong>
                <small>6s – 5 min</small>
              </button>
              <button aria-pressed={asset === 'signal'} onClick={() => selectAsset('signal')}>
                <RadioTower />
                <strong>Observatory</strong>
                <small>Last Signal · Sci-fi</small>
              </button>
              <button
                aria-pressed={asset !== 'signal' && asset !== 'film'}
                onClick={() => selectAsset('umbra')}
              >
                <Box />
                <strong>Product film</strong>
                <small>First Light · 12s</small>
              </button>
            </div>
            {asset === 'film' ? (
              <div className="runtime">
                <label>
                  <Clock3 /> Target length{' '}
                  <input
                    type="number"
                    min={6}
                    max={300}
                    step={1}
                    value={runtime}
                    onChange={(e) => setRuntime(e.target.value)}
                  />{' '}
                  seconds
                </label>
                <strong>{validRuntime ? clock(seconds) : '6–300 s'}</strong>
              </div>
            ) : asset === 'signal' ? (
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
                      .filter((a) => a !== 'signal' && a !== 'film')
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
            {asset === 'film' && (
              <>
                <details className="scripts">
                  <summary>Open a production or example</summary>
                  <p>
                    Build an editable storyboard from a saved shot plan. Changes to the current brief are not
                    used.
                  </p>
                  <div>
                    {data?.examples?.map((e) => (
                      <button disabled={busy} key={e.key} onClick={() => post('example', { key: e.key })}>
                        {e.title}
                      </button>
                    ))}
                  </div>
                  <label>
                    Production JSON
                    <input
                      disabled={busy}
                      type="file"
                      accept=".json"
                      onChange={async (e) => {
                        const file = e.currentTarget.files?.[0]
                        e.currentTarget.value = ''
                        if (!file) return
                        try {
                          if (file.size > 16 * 1024 * 1024)
                            throw Error('Choose a production file under 16 MB')
                          const { brief, style, treatment, shots, research, direction } = JSON.parse(
                            await file.text(),
                          )
                          await post('start', {
                            action: 'stage',
                            controls: { brief, style, treatment, shots, research, direction },
                          })
                        } catch (ex) {
                          err(String(ex))
                        }
                      }}
                    />
                  </label>
                </details>
                <Research
                  selection={selection}
                  setSelection={setSelection}
                  disabled={!!busy || storyDraft !== null}
                />
                {selection?.selected && (
                  <div className="ideaNotice">
                    Using “{selection.ideas[selection.selected - 1].title}” with your brief.{' '}
                    {storyDraft !== null ? 'Clear the draft to switch ideas.' : ''}
                  </div>
                )}
                <Art story={storyDraft || brief} value={direction} set={setDirection} />
                {!direction && (
                  <details>
                    <summary>Legacy preview looks · {style}</summary>
                    <StylePicker value={style} onChange={setStyle} auto={() => setStyle('auto')} />
                  </details>
                )}
              </>
            )}
            <div className="brief-label">
              Creative brief <span>Qwen4 · local</span>
            </div>
            <textarea
              autoFocus
              maxLength={4000}
              placeholder={
                asset === 'film'
                  ? 'Start with a person, a place or a feeling. Add any audience, genre or visual direction. Or let Kinetic invent a story.'
                  : undefined
              }
              disabled={writing}
              value={brief}
              onChange={(e) => describe(e.target.value)}
              aria-label="Creative brief"
            />
            {asset === 'film' && (
              <>
                <div className="writeTools">
                  <button disabled={busy || !validRuntime} onClick={writeStory}>
                    <Sparkles size={15} />
                    {writing
                      ? 'Writing locally…'
                      : storyDraft !== null
                        ? 'Write another draft'
                        : 'Write story'}
                  </button>
                  {storyDraft !== null ? (
                    <button disabled={writing} onClick={() => setStoryDraft(null)}>
                      Clear draft
                    </button>
                  ) : (
                    <small>Optional. You can also plan directly from your brief.</small>
                  )}
                </div>
                {storyDraft !== null && (
                  <label className="draftLabel">
                    Story to use · edit before planning
                    <textarea
                      aria-label="Story draft"
                      maxLength={1100}
                      disabled={writing}
                      value={storyDraft}
                      onChange={(e) => setStoryDraft(e.target.value)}
                    />
                  </label>
                )}
              </>
            )}
            {asset === 'film' && (
              <details className="library">
                <summary>Available sets, subjects and custom GLBs</summary>
                <p>
                  The written story can use any cast and setting. Boards can stage up to two human figures
                  with simple gestures. Dialogue and specific props may need further production.
                </p>
                <p>Sets · {locations.join(', ')}</p>
                <p>Subjects · {subjects.slice(0, -1).join(', ')}, or an empty scene.</p>
                <p>
                  Place an embedded GLB in assets and name it in the brief. You can also pick it in the shot
                  inspector.
                </p>
              </details>
            )}
            {error && <p role="alert">{error}</p>}
            {data?.locks.length ? (
              <p role="alert">Unlock all shots in the latest take before starting a new film.</p>
            ) : null}
            <div className="actions">
              {asset === 'film' && (
                <>
                  <button
                    className="sampleFilm"
                    disabled={busy || !!data?.locks.length}
                    onClick={() =>
                      post('start', {
                        action: 'sample',
                        asset,
                        style: style === 'auto' ? 'original' : style,
                        seconds: 180,
                        note: data?.filmBrief || FILM_BRIEF,
                        quality: 'board',
                      })
                    }
                  >
                    The Last Beacon · 3 min sample
                  </button>
                  <button
                    className="accent"
                    disabled={
                      busy ||
                      !validRuntime ||
                      (storyDraft !== null ? storyDraft.trim().length < 12 : !brief.trim() && !selection) ||
                      !!data?.locks.length
                    }
                    onClick={() =>
                      post('start', {
                        action: 'create',
                        research_id: selection?.research_id,
                        idea: selection?.selected,
                        note:
                          brief.trim() ||
                          (selection ? 'Develop the selected idea.' : 'Follow the approved story.'),
                        direction,
                        draft: storyDraft?.trim() || undefined,
                        asset,
                        style,
                        seconds,
                        quality: 'board',
                      })
                    }
                  >
                    Plan storyboard <ArrowRight />
                  </button>
                </>
              )}
              {['signal', 'umbra'].includes(asset) && (
                <button
                  disabled={busy || !!data?.locks.length}
                  onClick={() => post('start', { action: 'sample', asset, quality: 'board' })}
                  title="Build a storyboard from the bundled controls"
                >
                  Try sample
                </button>
              )}
              {asset !== 'film' &&
                (['board', 'preview'] as const).map((q) => (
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
