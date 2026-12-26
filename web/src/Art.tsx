import { useState, useEffect } from 'react'
import './art.css'

type Study = { key: string; role: string; crop: number[]; weight: number; note: string; exclude: string }
type Reference = {
  key: string
  title: string
  artist: string
  source: string
  license: string
  region?: { palette: string[] }
}
type Controls = Record<string, [string, number, number, number]>
export type Direction = {
  progression?: string[]
  title: string
  brief: string
  values: Record<string, number>
  palette?: string[]
  locks?: string[]
  references?: Study[]
  reason?: string
  warnings?: string[]
  clay?: boolean
}
const path = '/api/visual/'
async function request(endpoint: string, params?: object) {
  const res = await fetch(
    path + endpoint,
    params
      ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(params) }
      : {},
  )
  const result = await res.json()
  if (!res.ok) throw new Error(result.error)
  return result
}
function studies(rows: Study[] = []) {
  return rows.map((s) =>
    Object.assign({ role: 'Whole frame', note: '', exclude: '', crop: [0, 0, 1, 1], weight: 1 }, s),
  )
}
function StudyEditor({
  study,
  change,
  remove,
}: {
  study: Study
  change: (s: Study) => void
  remove: () => void
}) {
  const [info, set] = useState<Reference>()
  const [error, err] = useState('')
  const [x, y, w, h] = study.crop
  useEffect(() => {
    let live = true
    const id = setTimeout(
      () =>
        request('measure', study)
          .then((data) => {
            if (live) {
              set(data)
              err('')
            }
          })
          .catch((e) => {
            if (live) err(e.message)
          }),
      220,
    )
    return () => {
      clearTimeout(id)
      live = false
    }
  }, [study])
  return (
    <article>
      <div className="art-row">
        <div className="art-region">
          <img src={path + study.key + '.png'} alt={info?.title} />
          <i
            style={{ left: x * 100 + '%', top: y * 100 + '%', width: w * 100 + '%', height: h * 100 + '%' }}
          />
        </div>
        <div className="art-grow">
          <input
            aria-label="Study role"
            value={study.role}
            onChange={(e) => change({ ...study, role: e.target.value })}
          />
          <input
            placeholder="What to borrow"
            value={study.note}
            onChange={(e) => change({ ...study, note: e.target.value })}
          />
          <input
            placeholder="What to exclude"
            value={study.exclude}
            onChange={(e) => change({ ...study, exclude: e.target.value })}
          />
        </div>
      </div>
      <small>
        {info?.source ? (
          <a href={info.source} target="_blank" rel="noreferrer">
            {info.title}
          </a>
        ) : (
          info?.title
        )}{' '}
        · {info?.artist} · {info?.license}
      </small>
      <div className="art-row">
        {info?.region?.palette.map((c, i) => <span className="art-chip" key={i} style={{ background: c }} />)}
        <button onClick={remove}>Remove</button>
      </div>
      <div className="art-row">
        {['Left', 'Top', 'Width', 'Height', 'Weight'].map((name, i) => (
          <label className="art-grow" key={name}>
            {name}
            <input
              type="number"
              step=".01"
              min="0"
              max="1"
              value={i === 4 ? study.weight : study.crop[i]}
              onChange={(e) => {
                const v = Number(e.target.value)
                change(
                  i === 4
                    ? { ...study, weight: v }
                    : { ...study, crop: study.crop.map((n, j) => (i === j ? v : n)) },
                )
              }}
            />
          </label>
        ))}
      </div>
      {error && <p role="alert">{error}</p>}
    </article>
  )
}
export function Art({
  story,
  base,
  value,
  set,
}: {
  story: string
  base?: string
  value?: Direction
  set: (v?: Direction) => void
}) {
  const [brief, describe] = useState(value?.brief || ''),
    [topic, query] = useState(''),
    [busy, status] = useState(''),
    [error, err] = useState('')
  const [controls, manifest] = useState<Controls>({}),
    [refs, select] = useState<Study[]>(studies(value?.references)),
    [images, results] = useState<Reference[]>([])
  const [choices, options] = useState<Direction[]>([]),
    [evidence, explain] = useState(''),
    [topics, suggest] = useState<string[]>([])
  const [previews, show] = useState<Record<string, string>>({}),
    [edit, update] = useState('')
  useEffect(() => {
    request('controls')
      .then((m) => manifest(m.controls))
      .catch((e) => err(e.message))
  }, [])
  const run = async (label: string, fn: () => Promise<void>) => {
    status(label)
    err('')
    try {
      await fn()
    } catch (e) {
      err(String(e))
    } finally {
      status('')
    }
  }
  function changeStudies(next: Study[]) {
    select(next)
    if (value) set({ ...value, references: next })
  }
  function add(key: string) {
    changeStudies([
      ...refs,
      { key, role: 'Whole frame', weight: 1, crop: [0, 0, 1, 1], note: '', exclude: '' },
    ])
  }
  function choose(d: Direction) {
    set({ ...d, references: refs })
    update('')
  }
  function preview(d: Direction) {
    return run('Rendering a study on the workstation…', async () => {
      const p = await request('preview', { base, direction: d })
      show((prev) => ({ ...prev, [JSON.stringify(d)]: 'data:image/jpeg;base64,' + p.board }))
      if (p.warnings.length) err(p.warnings.join(' · '))
    })
  }
  return (
    <details className="art" open={value ? true : undefined}>
      <summary>Art direction · {value?.title || 'Custom brief and references'}</summary>
      <fieldset disabled={!!busy}>
        <textarea
          maxLength={2000}
          placeholder="Describe the faces, materials, spaces, light and rhythm…"
          value={brief}
          onChange={(e) => {
            describe(e.target.value)
            if (value) set({ ...value, brief: e.target.value })
          }}
        />
        <div className="art-row">
          <button
            onClick={() =>
              run('Reading story locally…', async () =>
                suggest(Object.values(await request('topics', { brief, story }))),
              )
            }
          >
            Suggest research topics
          </button>
          <label className="art-upload">
            Add image
            <input
              type="file"
              hidden
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (!f) return
                e.target.value = ''
                run('Adding local image…', async () => {
                  if (f.size > 8388608 || refs.length >= 10) throw Error('Up to ten studies, 8 MiB each')
                  const data = await new Promise<string>((resolve, reject) => {
                    const reader = new FileReader()
                    reader.onload = () => resolve(String(reader.result).split(',')[1])
                    reader.onerror = reject
                    reader.readAsDataURL(f)
                  })
                  add((await request('upload', { title: f.name, data })).key)
                })
              }}
            />
          </label>
        </div>
        {topics.map((t, i) => (
          <button key={i} onClick={() => query(t)}>
            {t}
          </button>
        ))}
        <input
          value={topic}
          placeholder="Separate public search topic"
          onChange={(e) => query(e.target.value)}
        />
        <div className="art-row">
          <button
            onClick={() =>
              run('Searching this workstation…', async () =>
                results(await request('library', { query: topic })),
              )
            }
          >
            Local library
          </button>
          <button
            disabled={!topic.trim()}
            onClick={() =>
              run('Finding public studies…', async () => {
                const r = await request('search', { topic })
                results(r)
                if (!r.length) err('No thumbnails found. Try a different topic.')
              })
            }
          >
            Search Openverse ↗
          </button>
        </div>
        <small>Only the topic above goes online when you search Openverse. Images are for study only.</small>
        <div className="art-images">
          {images.map((r) => (
            <button
              key={r.key}
              title={r.title + ' · ' + r.artist + ' · ' + r.license}
              disabled={refs.length >= 10}
              onClick={() => add(r.key)}
            >
              <img alt={r.title} src={path + r.key + '.png'} />
            </button>
          ))}
        </div>
        {refs.map((s, i) => (
          <StudyEditor
            key={s.key + i}
            study={s}
            change={(r) => changeStudies(refs.map((v, j) => (i === j ? r : v)))}
            remove={() => changeStudies(refs.filter((_, j) => i !== j))}
          />
        ))}
        <div className="art-row">
          <button
            disabled={!brief.trim()}
            onClick={() =>
              run('Local PPLX and Qwen4 are preparing two directions…', async () => {
                const r = await request('propose', { brief, story, references: refs })
                options(r.choices)
                explain(r.evidence)
                choose({
                  ...r.choices[0],
                  values: {
                    ...r.choices[0].values,
                    ...Object.fromEntries(
                      (value?.locks || [])
                        .filter((k) => k !== 'palette')
                        .map((k) => [k, value?.values[k] ?? controls[k][3]]),
                    ),
                  },
                  locks: value?.locks,
                  palette: value?.locks?.includes('palette') ? value.palette : r.choices[0].palette,
                })
              })
            }
          >
            Propose two directions
          </button>
          <button onClick={() => choose({ title: 'Manual', brief, values: {} })}>Set manually</button>
        </div>
        {evidence && <p>{evidence}</p>}
        {choices.map((d, i) => (
          <article key={i}>
            <div className="art-row">
              {d.palette?.map((c, j) => <span key={j} className="art-chip" style={{ background: c }} />)}
              <b>{d.title}</b>
            </div>
            <p>{d.reason}</p>
            <button
              onClick={() =>
                choose({
                  ...d,
                  values: {
                    ...d.values,
                    ...Object.fromEntries(
                      (value?.locks || [])
                        .filter((k) => k !== 'palette')
                        .map((k) => [k, value?.values[k] ?? controls[k][3]]),
                    ),
                  },
                  locks: value?.locks,
                  palette: value?.locks?.includes('palette') ? value.palette : d.palette,
                })
              }
            >
              Use direction
            </button>
            {base && <button onClick={() => preview(d)}>Test shots</button>}
            {previews[JSON.stringify(d)] && <img alt={d.title} src={previews[JSON.stringify(d)]} />}
          </article>
        ))}
        {value && (
          <>
            <h4>{value.title} · active</h4>
            {value.progression?.length === 3 && (
              <div className="art-row">
                Colour script{' '}
                {value.progression.map((c, i) => (
                  <label key={i}>
                    {['Opening', 'Middle', 'Close'][i]}
                    <input
                      type="color"
                      value={c}
                      onChange={(e) =>
                        choose({
                          ...value,
                          progression: value.progression?.map((v, j) => (i === j ? e.target.value : v)),
                        })
                      }
                    />
                  </label>
                ))}
                <button onClick={() => choose({ ...value, progression: [] })}>Use one palette</button>
              </div>
            )}
            {value.warnings?.map((w, i) => <p key={i}>{w}</p>)}
            <label>
              <input
                type="checkbox"
                checked={!!value.clay}
                onChange={(e) => choose({ ...value, clay: e.target.checked })}
              />{' '}
              Grey layout
            </label>
            <div className="art-row">
              {['Key', 'Rim', 'Shadow', 'Foliage'].map((k, i) => {
                const cols = ['#ffebd5', '#ffbd79', '#394354', '#678949'].map(
                  (c, j) => value.palette?.[j] || c,
                )
                return (
                  <label key={k}>
                    {k}
                    <input
                      type="color"
                      value={cols[i]}
                      onChange={(e) => {
                        cols[i] = e.target.value
                        choose({ ...value, palette: cols })
                      }}
                    />
                  </label>
                )
              })}
              <label>
                <input
                  type="checkbox"
                  checked={!!value.locks?.includes('palette')}
                  onChange={(e) =>
                    choose({
                      ...value,
                      locks: e.target.checked
                        ? [...(value.locks || []), 'palette']
                        : value.locks?.filter((k) => k !== 'palette'),
                    })
                  }
                />{' '}
                Lock palette
              </label>
            </div>
            {Array.from(new Set(Object.values(controls).map((c) => c[0]))).map((g) => (
              <details key={g}>
                <summary>{g}</summary>
                {Object.entries(controls)
                  .filter(([, c]) => c[0] === g)
                  .map(([k, [, min, max, v]]) => (
                    <div className="art-row" key={k}>
                      <span>{k.replaceAll('_', ' ')}</span>
                      <input
                        aria-label={k}
                        type="range"
                        min={min}
                        max={max}
                        step={k === 'extras' ? 1 : 0.01}
                        value={value.values[k] ?? v}
                        onChange={(e) =>
                          choose({ ...value, values: { ...value.values, [k]: Number(e.target.value) } })
                        }
                      />
                      <output>{value.values[k] ?? v}</output>
                      <label>
                        <input
                          type="checkbox"
                          checked={!!value.locks?.includes(k)}
                          onChange={(e) =>
                            choose({
                              ...value,
                              locks: e.target.checked
                                ? [...(value.locks || []), k]
                                : value.locks?.filter((n) => n !== k),
                            })
                          }
                        />{' '}
                        Lock
                      </label>
                    </div>
                  ))}
              </details>
            ))}
            <details>
              <summary>Actors, objects and shot overrides · JSON</summary>
              <textarea
                value={edit || JSON.stringify(value, null, 2)}
                onChange={(e) => update(e.target.value)}
              />
              <button
                disabled={!edit}
                onClick={() =>
                  run('Validating…', async () => {
                    const d = await request('validate', JSON.parse(edit))
                    set(d)
                    describe(d.brief)
                    select(d.references || [])
                    update('')
                  })
                }
              >
                Apply JSON
              </button>
            </details>
            {base && <button onClick={() => preview(value)}>Test current direction</button>}
            {previews[JSON.stringify(value)] && (
              <img alt="Sample shots" src={previews[JSON.stringify(value)]} />
            )}
            <button onClick={() => set(undefined)}>Clear direction</button>
          </>
        )}
      </fieldset>
      {busy && <p role="status">{busy}</p>}
      {error && <p role="alert">{error}</p>}
    </details>
  )
}
