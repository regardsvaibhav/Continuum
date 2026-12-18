let cfgPromise = null

export function config() {
  if (!cfgPromise) {
    cfgPromise = (async () => {
      let cfg = null
      try {
        const r = await fetch('/config.json', { cache: 'no-store' })
        if (r.ok) cfg = await r.json()
      } catch { /* local dev: no config.json */ }
      cfg = cfg || {}
      // apiUrl "" in config.json means same origin (the hosted single service)
      cfg.apiUrl = ('apiUrl' in cfg ? cfg.apiUrl : (import.meta.env.VITE_API_URL || 'http://localhost:8787')).replace(/\/$/, '')
      cfg.agentUrl = (cfg.agentUrl || import.meta.env.VITE_AGENT_URL || cfg.apiUrl + '/agent').replace(/\/$/, '')
      return cfg
    })()
  }
  return cfgPromise
}

let officer = localStorage.getItem('continuum.officer') || 'officer.anantnag'
export const getOfficer = () => officer
export const setOfficer = (o) => { officer = o; localStorage.setItem('continuum.officer', o) }

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.message || body?.error || `HTTP ${status}`)
    this.status = status
    this.body = body
  }
}

async function call(method, path, body, base) {
  const cfg = await config()
  const url = (base === 'agent' ? cfg.agentUrl : cfg.apiUrl + path)
  const r = await fetch(url, {
    method,
    headers: { 'content-type': 'application/json', 'x-officer': officer },
    body: body ? JSON.stringify(body) : undefined,
  })
  const text = await r.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = { message: text } }
  if (!r.ok) throw new ApiError(r.status, data)
  return data
}

export const encodeScenario = (s) =>
  btoa(unescape(encodeURIComponent(JSON.stringify(s)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')

export const api = {
  health: () => call('GET', '/health'),
  reference: () => call('GET', '/reference'),
  overview: (scenario, product) => call('GET', `/overview?product=${product}&scenario=${encodeScenario(scenario)}`),
  evaluate: (scenario, facility, product) => call('POST', '/evaluate', { scenario, facility, product }),
  trace: (scenario, segment) => call('GET', `/trace/${segment}?scenario=${encodeScenario(scenario)}`),
  lineage: () => call('GET', '/lineage'),
  thermal: () => call('GET', '/thermal'),
  plans: () => call('GET', '/plans'),
  plan: (id) => call('GET', `/plans/${id}`),
  createPlan: (scenario, facility, product) => call('POST', '/plans', { scenario, facility, product }),
  submit: (id, revision, planHash) => call('POST', `/plans/${id}/submit`, { revision, planHash }),
  approvals: () => call('GET', '/approvals'),
  decide: (id, decision, requestId, reason) =>
    call('POST', `/approvals/${id}/decision`, { decision, requestId, reason }),
  transfers: () => call('GET', '/transfers'),
  dispatch: (id) => call('POST', `/transfers/${id}/dispatch`),
  receive: (id, accepted) => call('POST', `/transfers/${id}/receive`, { accepted }),
  audit: () => call('GET', '/audit'),
  reset: () => call('POST', '/admin/reset'),
  ask: (question, scenario, facility, product, history) =>
    call('POST', '', { question, scenario, facility, product, history }, 'agent'),
}
