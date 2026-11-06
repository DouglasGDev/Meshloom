const PATHS = {
  mark: (
    <>
      <path d="M12 3.2 19.2 7.4v9.2L12 20.8 4.8 16.6V7.4Z" />
      <path d="M4.8 7.4 12 11.6l7.2-4.2M12 11.6v9.2" />
    </>
  ),
  cube: (
    <>
      <path d="M12 3.5 19 7.3v8.4l-7 3.8-7-3.8V7.3Z" />
      <path d="M5 7.3 12 11l7-3.7M12 11v8.5" />
    </>
  ),
  sphere: (
    <>
      <circle cx="12" cy="12" r="8" />
      <ellipse cx="12" cy="12" rx="8" ry="3.2" />
    </>
  ),
  move: (
    <>
      <path d="M12 3v18M3 12h18" />
      <path d="m8.5 6.5 3.5-3.5 3.5 3.5M8.5 17.5l3.5 3.5 3.5-3.5M6.5 8.5 3 12l3.5 3.5M17.5 8.5 21 12l-3.5 3.5" />
    </>
  ),
  trash: (
    <>
      <path d="M4.5 7h15M9 7V4.8h6V7M7 7l.9 12.2h8.2L17 7" />
      <path d="M10 10.5v5M14 10.5v5" />
    </>
  ),
  camera: (
    <>
      <path d="M3.5 8.5A2 2 0 0 1 5.5 6.5h1.7l1.3-2h7l1.3 2h1.7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2Z" />
      <circle cx="12" cy="12.5" r="3.3" />
    </>
  ),
  scan: (
    <>
      <path d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16" />
      <path d="M8 12h8" />
    </>
  ),
  sun: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4" />
    </>
  ),
  film: (
    <>
      <rect x="3.5" y="5" width="17" height="14" rx="2" />
      <path d="M8 5v14M16 5v14M3.5 10h4.5M3.5 14h4.5M16 10h4.5M16 14h4.5" />
    </>
  ),
  mic: (
    <>
      <rect x="9.2" y="3.5" width="5.6" height="10" rx="2.8" />
      <path d="M5.8 11.5a6.2 6.2 0 0 0 12.4 0M12 17.7V21M8.8 21h6.4" />
    </>
  ),
  list: (
    <>
      <path d="M9 6.5h11M9 12h11M9 17.5h11" />
      <path d="M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01" />
    </>
  ),
  terminal: (
    <>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2" />
      <path d="m7.5 9 3 3-3 3M13 15h3.5" />
    </>
  ),
  send: <path d="M4.5 12 20 4.5 14.8 20l-3-6.2Zm0 0 6.4 3.1" />,
  stop: <rect x="7" y="7" width="10" height="10" rx="1.5" />,
  gear: (
    <>
      <circle cx="12" cy="12" r="3.2" />
      <path d="M19.4 14.5a1.7 1.7 0 0 0 .34 1.87l.06.06-2.3 2.3-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1.03 1.56V20h-3.25v-.11a1.7 1.7 0 0 0-1.1-1.56 1.7 1.7 0 0 0-1.87.34l-.06.06-2.3-2.3.06-.06a1.7 1.7 0 0 0 .34-1.87 1.7 1.7 0 0 0-1.56-1.03H4v-3.25h.11a1.7 1.7 0 0 0 1.56-1.1 1.7 1.7 0 0 0-.34-1.87L5.27 7.2l2.3-2.3.06.06a1.7 1.7 0 0 0 1.87.34A1.7 1.7 0 0 0 10.53 3.74V3.6h3.25v.14a1.7 1.7 0 0 0 1.03 1.56 1.7 1.7 0 0 0 1.87-.34l.06-.06 2.3 2.3-.06.06a1.7 1.7 0 0 0-.34 1.87 1.7 1.7 0 0 0 1.56 1.03H20v3.25h-.11a1.7 1.7 0 0 0-1.56 1.1Z" />
    </>
  ),
  plus: <path d="M12 5v14M5 12h14" />,
  refresh: (
    <>
      <path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3" />
      <path d="M19.8 4.5v4.3h-4.3" />
    </>
  ),
  download: (
    <>
      <path d="M12 4v10" />
      <path d="m8 10.5 4 4 4-4" />
      <path d="M4.5 18.5h15" />
    </>
  ),
  play: <path d="M8 5.5v13l10-6.5Z" />,
  repeat: (
    <>
      <path d="M17 2.5 20.5 6 17 9.5" />
      <path d="M3.5 11V9.5A3.5 3.5 0 0 1 7 6h13.5" />
      <path d="M7 21.5 3.5 18 7 14.5" />
      <path d="M20.5 13v1.5A3.5 3.5 0 0 1 17 18H3.5" />
    </>
  ),
  pause: (
    <>
      <path d="M9 5.5v13M15 5.5v13" />
    </>
  ),
  close: <path d="m6 6 12 12M18 6 6 18" />,
  check: <path d="m5 12.5 4.5 4.5L19 7" />,
  alert: (
    <>
      <path d="M12 4.5 21 19.5H3Z" />
      <path d="M12 9.5v4.2M12 16.7h.01" />
    </>
  ),
  eye: (
    <>
      <path d="M2.8 12S6.2 5.8 12 5.8 21.2 12 21.2 12 17.8 18.2 12 18.2 2.8 12 2.8 12Z" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),
  image: (
    <>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2" />
      <circle cx="8.6" cy="9.6" r="1.5" />
      <path d="m4.5 17 4.6-4.6 3.4 3.4 2.6-2.6 4.4 4.4" />
    </>
  ),
  chevron: <path d="m8.5 5.5 6.5 6.5-6.5 6.5" />,
  arrow: <path d="M4 12h15m-5.5-5.5L19 12l-5.5 5.5" />,
  display: (
    <>
      <rect x="3" y="4.5" width="18" height="12" rx="1.8" />
      <path d="M8.5 20h7M12 16.5V20" />
    </>
  ),
  link: (
    <>
      <path d="M10 14.5a4.2 4.2 0 0 0 6 0l2.4-2.4a4.24 4.24 0 0 0-6-6L11 7.5" />
      <path d="M14 9.5a4.2 4.2 0 0 0-6 0L5.6 12a4.24 4.24 0 0 0 6 6l1.4-1.4" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="8" />
      <path d="M12 7.5V12l3 2" />
    </>
  ),
  layers: (
    <>
      <path d="m12 3.5 8 4.3-8 4.3-8-4.3Z" />
      <path d="m4 12.2 8 4.3 8-4.3M4 16.5l8 4.3 8-4.3" />
    </>
  ),
}

export default function Icon({ name, size = 14, className = '' }) {
  const path = PATHS[name] || PATHS.cube
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {path}
    </svg>
  )
}
