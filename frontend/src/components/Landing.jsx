import { useEffect, useRef, useState } from 'react'
import { TEAM, LinkedInMark } from './About'
import '../landing.css'

// The opening page: a scroll-driven winter valley hero, then the problem, the worked example, how it works, the
// approval procedure, the guarantees, the team and the way in. It sits outside the app shell.

// ------------------------------------------------------------------ motion helpers
function useInView(ref, { once = true, margin = '0px 0px -8% 0px' } = {}) {
  const [v, setV] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el || typeof IntersectionObserver === 'undefined') { setV(true); return }
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { setV(true); if (once) io.disconnect() } else if (!once) setV(false)
    }, { rootMargin: margin })
    io.observe(el)
    return () => io.disconnect()
  }, [ref, once, margin])
  return v
}

function useScrollProgress(ref, startAt = 0, endAt = 1) {
  const [p, setP] = useState(0)
  const [y, setY] = useState(0)
  useEffect(() => {
    let raf = 0
    const measure = () => {
      raf = 0
      setY(window.scrollY)
      const el = ref.current
      if (!el) return
      const r = el.getBoundingClientRect()
      const vh = window.innerHeight
      const span = r.height + (startAt - endAt) * vh
      setP(span <= 0 ? 0 : Math.max(0, Math.min(1, (startAt * vh - r.top) / span)))
    }
    const on = () => { if (!raf) raf = requestAnimationFrame(measure) }
    measure()
    window.addEventListener('scroll', on, { passive: true })
    window.addEventListener('resize', on)
    return () => { cancelAnimationFrame(raf); window.removeEventListener('scroll', on); window.removeEventListener('resize', on) }
  }, [ref, startAt, endAt])
  return { progress: p, scrollY: y }
}

const mapRange = (v, a, b, c, d) => c + (d - c) * Math.max(0, Math.min(1, (v - a) / (b - a)))

function Reveal({ children, as: Tag = 'div', delay = 0, from = 'translateY(28px)', margin, className = '', style }) {
  const ref = useRef(null)
  const inView = useInView(ref, margin ? { margin } : undefined)
  return (
    <Tag ref={ref} className={`reveal ${inView ? 'in' : ''} ${className}`}
      style={{ ...style, '--reveal-delay': `${delay}s`, '--reveal-from': from }}>{children}</Tag>
  )
}

function CountUp({ to, decimals = 0, suffix = '' }) {
  const ref = useRef(null)
  const inView = useInView(ref)
  const [v, setV] = useState(0)
  useEffect(() => {
    if (!inView) return
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { setV(to); return }
    let raf, t0
    const step = (t) => {
      t0 ??= t
      const k = Math.min(1, (t - t0) / 1400)
      setV(to * (1 - Math.pow(1 - k, 3)))
      if (k < 1) raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [inView, to])
  return <span ref={ref}>{v.toLocaleString('en-IN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}{suffix}</span>
}

// ------------------------------------------------------------------ the valley
const seeded = (s) => () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646

function Valley() {
  const ref = useRef(null)
  useEffect(() => {
    const cv = ref.current
    const ctx = cv.getContext('2d')
    const rnd = seeded(11)
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    let w = 0, h = 0, raf = 0
    const flakes = Array.from({ length: 170 }, () => ({ x: rnd(), y: rnd(), r: 0.6 + rnd() * 1.9, s: 0.25 + rnd() * 0.7, d: rnd() * 6 }))
    // ridge profile: a sum of sines per layer
    const ridge = (x, k) => {
      const a = 0.24 + k * 0.07
      return a + Math.sin(x * (3.1 + k) + k * 2) * 0.05 + Math.sin(x * (7.3 - k) + k) * 0.025 + Math.sin(x * 17 + k * 5) * 0.01
    }
    // the network, in 0..1 screen space: the highway runs up the valley, side roads branch to hospitals
    const road = [[0.06, 0.94], [0.2, 0.86], [0.33, 0.83], [0.46, 0.76], [0.58, 0.74], [0.7, 0.68], [0.84, 0.66], [0.97, 0.6]]
    const branches = [
      { pts: [[0.33, 0.83], [0.3, 0.74], [0.25, 0.69]], closed: false },
      { pts: [[0.58, 0.74], [0.62, 0.84], [0.7, 0.9]], closed: false },
      { pts: [[0.7, 0.68], [0.74, 0.6], [0.79, 0.56]], closed: true },
      { pts: [[0.46, 0.76], [0.44, 0.66], [0.4, 0.62]], closed: false },
      { pts: [[0.84, 0.66], [0.88, 0.76], [0.93, 0.8]], closed: false },
    ]
    const sites = [
      { p: [0.25, 0.69], st: 0 }, { p: [0.7, 0.9], st: 2 }, { p: [0.79, 0.56], st: 1 }, { p: [0.4, 0.62], st: 0 },
      { p: [0.93, 0.8], st: 0 }, { p: [0.2, 0.86], st: 0 }, { p: [0.58, 0.74], st: 2 }, { p: [0.84, 0.66], st: 0 },
      { p: [0.46, 0.76], st: 1 },
    ]
    const depots = [[0.06, 0.94], [0.97, 0.6], [0.33, 0.83]]
    const COL = ['#0aac23', '#fbb315', '#dc3c3d']

    const resize = () => {
      const dpr = Math.min(devicePixelRatio || 1, 2)
      w = cv.clientWidth; h = cv.clientHeight
      cv.width = w * dpr; cv.height = h * dpr
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }
    const P = ([x, y]) => [x * w, (y - 0.31) * h]  // the network sits above the wordmark
    const along = (pts, u) => {
      const seg = pts.length - 1, f = u * seg, i = Math.min(seg - 1, Math.floor(f)), k = f - i
      return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k]
    }
    const line = (pts) => { ctx.beginPath(); pts.forEach((q, i) => { const [x, y] = P(q); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y) }) }

    const draw = (t) => {
      ctx.clearRect(0, 0, w, h)
      const sky = ctx.createLinearGradient(0, 0, 0, h)
      sky.addColorStop(0, '#f6f8fa'); sky.addColorStop(1, '#e8edf2')
      ctx.fillStyle = sky; ctx.fillRect(0, 0, w, h)
      // ridges, back to front
      for (let k = 0; k < 4; k++) {
        const drift = (t / 90000) * (k + 1)
        ctx.beginPath(); ctx.moveTo(0, h)
        for (let x = 0; x <= w; x += 6) ctx.lineTo(x, h * (ridge(x / w + drift, k) + k * 0.075))
        ctx.lineTo(w, h); ctx.closePath()
        ctx.fillStyle = ['#dde3ea', '#cfd7e0', '#e4e9ee', '#f1f4f7'][k]
        ctx.fill()
        ctx.strokeStyle = `rgba(80,95,110,${0.1 + k * 0.05})`; ctx.lineWidth = 1
        ctx.beginPath()
        for (let x = 0; x <= w; x += 6) { const y = h * (ridge(x / w + drift, k) + k * 0.075); x ? ctx.lineTo(x, y) : ctx.moveTo(x, y) }
        ctx.stroke()
      }
      // contour hatching on the nearest slope
      ctx.strokeStyle = 'rgba(80,95,110,0.08)'
      for (let i = 0; i < 9; i++) {
        ctx.beginPath()
        for (let x = 0; x <= w; x += 8) { const y = h * (0.5 + i * 0.03 + Math.sin(x / w * 5 + i) * 0.012); x ? ctx.lineTo(x, y) : ctx.moveTo(x, y) }
        ctx.stroke()
      }
      // roads
      ctx.lineCap = 'round'
      line(road); ctx.strokeStyle = '#5f6770'; ctx.lineWidth = 2.2; ctx.setLineDash([]); ctx.stroke()
      branches.forEach((b) => {
        line(b.pts)
        if (b.closed) {
          ctx.strokeStyle = `rgba(220,60,61,${0.55 + 0.45 * Math.sin(t / 380)})`; ctx.setLineDash([6, 6]); ctx.lineWidth = 2.4
        } else { ctx.strokeStyle = '#8a929b'; ctx.setLineDash([]); ctx.lineWidth = 1.4 }
        ctx.stroke()
      })
      ctx.setLineDash([])
      // supply pulses
      const pulse = (pts, u, col) => {
        const [x, y] = P(along(pts, u))
        ctx.fillStyle = col; ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fill()
        ctx.strokeStyle = col; ctx.globalAlpha = 0.25; ctx.beginPath(); ctx.arc(x, y, 7, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1
      }
      for (let i = 0; i < 3; i++) pulse(road, ((t / 9000) + i / 3) % 1, '#1f5fbf')
      branches.forEach((b, i) => { if (!b.closed) pulse(b.pts, ((t / 4200) + i * 0.29) % 1, '#00b894') })
      // depots
      depots.forEach((d) => { const [x, y] = P(d); ctx.fillStyle = '#2b3138'; ctx.fillRect(x - 5, y - 5, 10, 10); ctx.fillStyle = '#fff'; ctx.fillRect(x - 2, y - 2, 4, 4) })
      // hospitals
      sites.forEach((s, i) => {
        const [x, y] = P(s.p)
        if (s.st === 2) {
          const k = ((t / 1600) + i * 0.3) % 1
          ctx.strokeStyle = COL[2]; ctx.globalAlpha = 1 - k; ctx.lineWidth = 1.5
          ctx.beginPath(); ctx.arc(x, y, 6 + k * 18, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1
        }
        ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(x, y, 7, 0, Math.PI * 2); ctx.fill()
        ctx.fillStyle = COL[s.st]; ctx.beginPath(); ctx.arc(x, y, 5, 0, Math.PI * 2); ctx.fill()
      })
      // snow
      flakes.forEach((f) => {
        const y = ((f.y + (t / 1000) * f.s * 0.05) % 1) * h
        const x = (f.x * w + Math.sin(t / 1500 + f.d) * 14 + w) % w
        ctx.fillStyle = 'rgba(120,138,156,0.45)'; ctx.beginPath(); ctx.arc(x, y, f.r, 0, Math.PI * 2); ctx.fill()
      })
    }
    const loop = (t) => { last = t; draw(t); raf = requestAnimationFrame(loop) }
    resize(); draw(0)
    let last = 0
    const ro = new ResizeObserver(() => { resize(); draw(last) })
    ro.observe(cv)
    if (!still) raf = requestAnimationFrame(loop)
    const onVis = () => { cancelAnimationFrame(raf); if (!document.hidden && !still) raf = requestAnimationFrame(loop) }
    addEventListener('resize', resize); document.addEventListener('visibilitychange', onVis)
    return () => { ro.disconnect(); cancelAnimationFrame(raf); removeEventListener('resize', resize); document.removeEventListener('visibilitychange', onVis) }
  }, [])
  return <canvas ref={ref} className="valley" aria-hidden="true" />
}

// ------------------------------------------------------------------ content
const BOARD = [
  ['Hospital A · Kokernag', 'Amoxicillin · runs out 18 h before delivery', 'Transfer', 'crit'],
  ['NH-44 · Banihal', 'Snow · delivery day 3 → day 7', 'Track', 'warn'],
  ['Lidder road · Pahalgam', 'Closed · source dropped', 'Reroute', 'crit'],
  ['Cold box SH-07', 'Below 2 °C at 5.3 h if it waits', 'Divert', 'warn'],
  ['Hospital B · Anantnag', 'Spare 1,200 units after own reserve', 'Source', 'ok'],
  ['Central depot', 'Requisition 400 units · simulated', 'Draft', 'ok'],
]
const STAGES = [
  ['See', 'A map of 30 hospitals and 5 stores. Close a road, delay the highway or raise demand and watch which facilities turn red.'],
  ['Plan', 'For a facility at risk, Continuum finds nearby stock that can be spared after each source keeps its own use and reserve.'],
  ['Approve', 'A named officer from the right district reviews the plan. Step Functions waits for that decision, never for the model.'],
  ['Move', 'Stock is rechecked and reserved in one conditional transaction, then dispatched and received with an audit trail.'],
]
const SOP = [
  ['Set the scenario', 'Officer', 'Road closures, delays, demand', 'A what-if that never touches live stock', 'None: it is a simulation'],
  ['Project stock', 'Calculation engine', 'Usable lots, daily use, delivery date', 'Hours until it runs out, reserve gap', 'Shown with the calculation'],
  ['Find sources', 'Calculation engine', 'Nearby authorised facilities', 'Proposed transfers and every exclusion with its reason', 'Sources keep their own reserve'],
  ['Ask the planner', 'Planning agent', 'A question in plain words', 'An answer whose every number is checked against tool output', 'It can draft, never approve'],
  ['Submit for review', 'Officer', 'A draft plan and its hash', 'An approval request', 'Plan hash must still match'],
  ['Approve', 'Officer of the source district', 'The approval request', 'A decision tied to a named person', 'Other districts are refused'],
  ['Recheck and reserve', 'Workflow', 'The approved plan', 'Stock reserved in one conditional transaction', 'Fails instead of overselling'],
  ['Dispatch and receive', 'Sending and receiving facilities', 'Reserved transfer', 'Stock on the road, then on the shelf', 'Receipt recorded in the audit log'],
]
const GUARANTEES = [
  ['Nothing moves without a named approval', 'The model drafts. A district officer decides, and the decision is recorded with their name.'],
  ['Every number is checked', 'Each figure the planner quotes must appear in the output of a tool it called, or it is flagged.'],
  ['Sources stay safe', 'A hospital only gives what is left after its own use until delivery and its own reserve.'],
  ['Exclusions are explained', 'Road closed, lot on hold, expires before use, no spare stock: every source not used says why.'],
  ['Replays never double count', 'Approving the same request twice reserves nothing twice. A conflicting plan is rejected.'],
  ['Honest about its data', 'All stock and reports are synthetic. Town names are used only for geography.'],
]

export default function Landing({ onEnter }) {
  const hero = useRef(null)
  const flow = useRef(null)
  const [clock, setClock] = useState('')
  const { progress: p, scrollY } = useScrollProgress(hero, 0, 1)
  const { progress: fp } = useScrollProgress(flow, 0.7, 0.6)
  useEffect(() => {  // a link such as /#about lands on its section
    if (location.hash) setTimeout(() => document.querySelector(location.hash)?.scrollIntoView(), 300)
  }, [])
  useEffect(() => {
    const tick =() => setClock(new Date().toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour12: false }) + ' IST')
    tick()
    const id = setInterval(tick, 1000)
    return () => clearInterval(id)
  }, [])

  const wordScale = mapRange(p, 0, 1, 1, 1.45)
  const wordY = mapRange(p, 0, 1, 0, -14)
  const wordOp = mapRange(p, 0.1, 0.65, 1, 0)
  const sceneScale = mapRange(p, 0, 1, 1, 1.35)
  const sideX = mapRange(p, 0, 0.4, 0, -120)
  const sideOp = mapRange(p, 0, 0.35, 1, 0)
  const fade = mapRange(p, 0.7, 1, 0, 1)

  return (
    <div className="landing">
      <header className={`l-top ${scrollY > 40 ? 'past' : ''}`}>
        <a className="l-brand" href="#top" onClick={(e) => { e.preventDefault(); scrollTo({ top: 0, behavior: 'smooth' }) }}>
          <span className="mark" /><span>Continuum</span>
        </a>
        <nav className="l-nav">
          <a href="#how">How it works</a><a href="#procedure">Procedure</a><a href="#about">About us</a>
          <button className="l-cta" onClick={() => onEnter('situation')}>Open the app</button>
        </nav>
      </header>

      <div ref={hero} className="l-hero" id="top">
        <div className="l-stage">
          <div className="l-scene" style={{ transform: `scale(${sceneScale})` }}><Valley /></div>
          <div className="l-board" style={{ transform: `translateX(${sideX}px)`, opacity: sideOp }}>
            <div className="l-board-head micro"><span>Stock board</span><span>Illustrative</span></div>
            {BOARD.map(([n, note, tag, st], i) => (
              <div key={n} className="l-board-row" style={{ animationDelay: `${1.1 + i * 0.12}s` }}>
                <div className="row spread"><span className="n">{n}</span><span className={`micro st ${st}`}>{st === 'crit' ? 'Critical' : st === 'warn' ? 'Watch' : 'Ready'}</span></div>
                <div className="row spread"><span className="note">{note}</span><span className="micro tag">{tag}</span></div>
              </div>
            ))}
          </div>
          <div className="l-captions micro" style={{ opacity: wordOp }}>
            {[['You are', 'now entering'], [`Time: ${clock}`, 'Scroll', 'to explore'], ['Winter medical', 'supply planning', 'for the Kashmir valley'], ['WeMakeDevs × AWS', 'Winter Hacks 2026', 'Team MKBA']].map((c, i) => (
              <div key={i} style={{ animationDelay: `${0.8 + i * 0.12}s` }}>{c.map((l) => <div key={l}>{l}</div>)}</div>
            ))}
          </div>
          <h1 className="l-word" style={{ transform: `translateY(${wordY}vh) scale(${wordScale})`, opacity: wordOp }}>
            <span>Continuum</span>
          </h1>
          <div className="l-fade" style={{ opacity: fade }} />
        </div>
      </div>

      <section className="l-sec l-statement">
        <Reveal from="none" className="micro l-kicker">The problem</Reveal>
        <h2>
          {'Snow closes the road. Patients still need medicine. Continuum finds the stock before a hospital runs out.'.split(' ').map((w, i) => (
            <Reveal as="span" key={i} delay={i * 0.04} margin="0px 0px -10% 0px" className="l-wordin">{w}</Reveal>
          ))}
        </h2>
        <Reveal as="p" from="none" delay={0.5} className="l-lede">
          Every winter NH-44 closes at Banihal and hospitals in the Kashmir valley lose their deliveries just as respiratory
          illness peaks. A district supply officer has to decide, fast, which hospital will run out, how much stock has to
          move today, and who can spare it without putting their own patients at risk.
        </Reveal>
      </section>

      <section className="l-sec">
        <div className="l-head"><span className="micro muted">[A]</span><span className="l-h">One hospital, one storm</span><span className="micro muted grow-r">The worked example, as the app computes it</span></div>
        <div className="l-nums">
          {[
            [5000, 0, '', 'units on the shelf', 'Amoxicillin at Hospital A · Kokernag'],
            [800, 0, '/day', 'winter demand', 'up from 500 a day'],
            [6.25, 2, ' days', 'until it runs out', 'the truck now comes on day 7'],
            [18, 0, ' h', 'short before delivery', '600 units of demand unmet'],
            [1600, 0, '', 'units needed today', 'to keep the 1,000-unit reserve'],
            [1200, 0, ' + 400', 'units moved', 'from Hospital B and Hospital C'],
          ].map(([v, d, s, l, sub], i) => (
            <Reveal key={l} delay={(i % 3) * 0.1} className="l-num">
              <div className="v"><CountUp to={v} decimals={d} suffix={s} /></div>
              <div className="micro">{l}</div>
              <div className="sub">{sub}</div>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="l-sec" id="how">
        <div className="l-head"><span className="micro muted">[B]</span><span className="l-h">How it works</span><span className="micro muted grow-r">The model helps think; deterministic code moves stock</span></div>
        <div className="l-stages">
          {STAGES.map(([t, d], i) => (
            <Reveal key={t} delay={i * 0.12} from="translateY(40px)" className="l-stagecard">
              <div className="micro l-kicker">Stage 0{i + 1}</div>
              <div className="t">{t}</div>
              <p>{d}</p>
            </Reveal>
          ))}
          <DrawnRule />
        </div>
      </section>

      <section className="l-sec l-flow" id="procedure">
        <div className="l-flow-side">
          <div className="micro l-kicker">Workflow &amp; procedure</div>
          <h2>From a closed road to stock on the shelf.</h2>
          <p>Eight steps. Each names who acts, what goes in, what comes out, and the check that has to pass.</p>
          <ul>
            <li><span className="micro">[1-4]</span>Plan, with the model's help<span className="r">01-04</span></li>
            <li><span className="micro">[5-8]</span>Decide and move, without it<span className="r">05-08</span></li>
          </ul>
        </div>
        <div ref={flow} className="l-steps">
          <div className="l-rail" /><div className="l-rail on" style={{ transform: `scaleY(${fp})` }} />
          <ol>
            {SOP.map(([t, who, inp, out, gate], i) => (
              <Reveal as="li" key={t} from="translateX(30px)" margin="0px 0px -12% 0px">
                <StepNum n={i + 1} />
                <div className="t">{t}</div>
                <dl>
                  {[['Owner', who], ['Input', inp], ['Output', out], ['Check', gate]].map(([k, v]) => (
                    <div key={k}><dt className={`micro ${k === 'Check' ? 'gate' : ''}`}>{k}</dt><dd>{v}</dd></div>
                  ))}
                </dl>
              </Reveal>
            ))}
          </ol>
        </div>
      </section>

      <section className="l-sec">
        <div className="micro l-kicker" style={{ marginBottom: 32 }}>What you can rely on</div>
        <div className="l-caps">
          {GUARANTEES.map(([t, d], i) => (
            <Reveal key={t} delay={(i % 3) * 0.1} className="l-cap"><div className="t">{t}</div><p>{d}</p></Reveal>
          ))}
        </div>
      </section>

      <section className="l-sec" id="about">
        <div className="micro l-kicker" style={{ marginBottom: 32 }}>About us</div>
        <Reveal as="h2" from="none" className="l-abouth">Team MKBA: two final-year students building a planner that keeps winter hospitals stocked.</Reveal>
        <div className="l-caps two-col">
          {TEAM.map((m, i) => (
            <Reveal key={m.name} delay={i * 0.1} className="l-cap">
              <div className="t">{m.name}</div>
              <p>{m.school}</p>
              <a className="btn sm" href={m.linkedin} target="_blank" rel="noreferrer"><LinkedInMark /> LinkedIn</a>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="l-enter">
        <div className="l-rings"><Reveal from="scale(0.6)" className="ring"><span /><span /></Reveal></div>
        <Reveal as="h2">Enter Continuum</Reveal>
        <div className="l-btns">
          <button className="l-cta big" onClick={() => onEnter('situation')}>Open the situation map</button>
          <button className="l-ghost" onClick={() => onEnter('planner')}>Ask the planner</button>
          <button className="l-ghost" onClick={() => onEnter('approvals')}>Review approvals</button>
        </div>
      </section>

      <footer className="l-foot">
        <span className="micro">Continuum · Winter medical supply planning · Synthetic data</span>
        <span className="r"><span className="micro">Built by Team MKBA</span><span>{TEAM.map((m) => m.name).join(', ')}</span></span>
      </footer>
    </div>
  )
}

function StepNum({ n }) {
  const ref = useRef(null)
  const lit = useInView(ref, { once: false, margin: '-45% 0px -45% 0px' })
  return <span ref={ref} className={`l-stepnum micro ${lit ? 'lit' : ''}`}>{n}</span>
}

function DrawnRule() {
  const ref = useRef(null)
  const v = useInView(ref)
  return <span ref={ref} aria-hidden="true" className="l-drawn" style={{ transform: `scaleX(${v ? 1 : 0})` }} />
}
