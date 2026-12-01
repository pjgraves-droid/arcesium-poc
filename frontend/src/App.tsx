import { useEffect, useState } from 'react';
import V1App from './V1App';
import V2App from './v2/V2App';

type Version = 'v1' | 'v2';

function initialVersion(): Version {
  const fromUrl = new URLSearchParams(window.location.search).get('v');
  if (fromUrl === '1' || fromUrl === 'v1') return 'v1';
  if (fromUrl === '2' || fromUrl === 'v2') return 'v2';
  return (localStorage.getItem('meridian.version') as Version) || 'v2';
}

export function VersionSwitch({ version, onChange, dark = false }: { version: Version; onChange: (v: Version) => void; dark?: boolean }) {
  const opts: { id: Version; label: string; sub: string }[] = [
    { id: 'v1', label: 'v1', sub: 'POC' },
    { id: 'v2', label: 'v2', sub: 'Institutional' },
  ];
  return (
    <div
      role="tablist"
      aria-label="Application version"
      data-testid="version-switch"
      className={`inline-flex items-center p-0.5 rounded-full border ${dark ? 'bg-white/5 border-white/15' : 'bg-[#F7F4EF] border-[#E0D2C0]'}`}
    >
      {opts.map((o) => {
        const active = version === o.id;
        return (
          <button
            key={o.id}
            role="tab"
            aria-selected={active}
            onClick={() => onChange(o.id)}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-semibold transition ${
              active ? 'bg-[#D58A5D] text-[#2A3037] shadow-sm' : dark ? 'text-white/70 hover:text-white' : 'text-[#5C646B] hover:text-[#2A3037]'
            }`}
          >
            <span className="font-bold">{o.label}</span>
            <span className={`font-medium ${active ? 'text-[#2A3037]/75' : 'opacity-70'}`}>{o.sub}</span>
          </button>
        );
      })}
    </div>
  );
}

export default function App() {
  const [version, setVersion] = useState<Version>(initialVersion);
  useEffect(() => {
    localStorage.setItem('meridian.version', version);
    const url = new URL(window.location.href);
    url.searchParams.set('v', version === 'v1' ? '1' : '2');
    window.history.replaceState(null, '', url);
    document.title = version === 'v1' ? 'Meridian Ops · v1' : 'Meridian Ops · v2 Institutional';
  }, [version]);
  return version === 'v1' ? (
    <V1App switcher={<VersionSwitch version={version} onChange={setVersion} />} />
  ) : (
    <V2App switcher={<VersionSwitch version={version} onChange={setVersion} dark />} />
  );
}
