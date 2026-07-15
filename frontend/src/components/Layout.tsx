import { NavLink, Outlet } from 'react-router-dom'

const links = [
  { to: '/', label: 'Dashboard' },
  { to: '/upload', label: 'Upload' },
  { to: '/analysis', label: 'Progress' },
  { to: '/results', label: 'Results' },
]

export function Layout() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-[var(--line)] bg-white/50 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <NavLink to="/" className="display text-lg font-semibold tracking-tight text-[var(--ink)]">
            Agentic Data Analyst
          </NavLink>
          <nav className="flex flex-wrap items-center gap-1 text-sm">
            {links.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                className={({ isActive }) =>
                  [
                    'rounded-md px-3 py-1.5 transition',
                    isActive
                      ? 'bg-[var(--accent)] text-white'
                      : 'text-[var(--muted)] hover:bg-white/70 hover:text-[var(--ink)]',
                  ].join(' ')
                }
                end={link.to === '/'}
              >
                {link.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <Outlet />
    </div>
  )
}
