export const TEAM = [
  {
    name: 'Virag Tiwari',
    school: 'Final-year Information Technology Engineering, RGIPT · Co-founder, Orange Cat Technologies',
    linkedin: 'https://www.linkedin.com/in/virag-tiwari-11ba0727b/',
  },
  {
    name: 'Vaibhav',
    school: 'Final-year Electrical Engineering, RGIPT',
    linkedin: 'https://www.linkedin.com/in/vaibhavrgipt/',
  },
]

const initials = (n) => n.split(' ').map((w) => w[0]).slice(0, 2).join('').toUpperCase()

/** LinkedIn's "in" mark, inline so it needs no network. */
export function LinkedInMark({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <rect width="24" height="24" rx="3" fill="#0A66C2" />
      <path fill="#fff" d="M6.94 9.5H4.1V19h2.84V9.5ZM5.52 5a1.65 1.65 0 1 0 0 3.3 1.65 1.65 0 0 0 0-3.3ZM19.9 13.6c0-2.6-1.4-4.3-3.6-4.3-1.2 0-2 .6-2.5 1.2V9.5H11V19h2.84v-5c0-1.3.6-2.1 1.7-2.1 1 0 1.5.7 1.5 2.1V19h2.84v-5.4Z" />
    </svg>
  )
}

export default function About() {
  return (
    <div className="about">
      <div className="micro">Team MKBA</div>
      <h2 className="about-lead">Two final-year students building a planner that keeps winter hospitals stocked.</h2>
      <p className="about-body">
        Continuum shows a district supply officer which hospitals will run out before the next delivery, finds stock
        nearby that can be spared safely, and moves it only after a named officer approves.
      </p>
      <div className="team">
        {TEAM.map((m) => (
          <div key={m.name} className="member">
            <div className="avatar">{initials(m.name)}</div>
            <div className="member-name">{m.name}</div>
            <div className="member-school">{m.school}</div>
            <a className="btn sm member-link" href={m.linkedin} target="_blank" rel="noreferrer">
              <LinkedInMark /> LinkedIn
            </a>
          </div>
        ))}
      </div>
    </div>
  )
}
