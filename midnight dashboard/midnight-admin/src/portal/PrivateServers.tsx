import { useState } from 'react';
import { Check, Link2, Trash2 } from 'lucide-react';
import { portal } from '../api/client';
import { GameIcon, Panel, Spinner } from '../components/ui/basics';
import { useGames } from '../lib/games';
import { useToast } from '../lib/toast';

const VALID = /^https:\/\/(www\.)?roblox\.com\/\S{5,280}$/;

function Row({ code, name, saved, onChange }: { code: string; name: string; saved: string | undefined; onChange: (links: Record<string, string>) => void }) {
  const toast = useToast();
  const [value, setValue] = useState(saved ?? '');
  const [busy, setBusy] = useState(false);
  const dirty = value.trim() !== (saved ?? '');
  const bad = value.trim() !== '' && !VALID.test(value.trim());
  const save = async (link: string | null) => {
    setBusy(true);
    try {
      onChange((await portal.setPrivateServer(code, link)).private_servers);
      if (!link) setValue('');
      toast.success(link ? `${name} server saved` : `${name} server removed`);
    } catch (e) {
      toast.apiError(e, 'Could not save the link');
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className="flex flex-wrap items-center gap-2.5 py-2.5">
      <GameIcon code={code} size={22} />
      <span className="w-40 shrink-0 truncate text-sm font-medium">{name}</span>
      <label htmlFor={`ps-${code}`} className="sr-only">Private server link for {name}</label>
      <input id={`ps-${code}`} className={`input h-8 min-w-[220px] flex-1 text-xs ${bad ? 'border-brand/60' : ''}`} placeholder="https://www.roblox.com/share?code=…" value={value} onChange={(e) => setValue(e.target.value)} />
      {dirty ? (
        <button type="button" className="btn btn-xs btn-primary" disabled={busy || bad || !value.trim()} onClick={() => save(value.trim())}>{busy ? <Spinner className="h-3 w-3" /> : <Check className="h-3 w-3" />}Save</button>
      ) : saved ? (
        <button type="button" className="btn btn-xs" disabled={busy} onClick={() => save(null)} aria-label={`Remove ${name} link`}>{busy ? <Spinner className="h-3 w-3" /> : <Trash2 className="h-3 w-3" />}</button>
      ) : null}
    </li>
  );
}

export function PrivateServers({ games, links, onChange }: { games: string[]; links: Record<string, string>; onChange: (links: Record<string, string>) => void }) {
  const { get } = useGames();
  if (!games.length) return null;
  return (
    <Panel title="My private servers" id="ps" actions={<span className="flex items-center gap-1.5 text-xs text-muted"><Link2 className="h-3.5 w-3.5" />Share in a ticket with /ps send</span>}>
      <ul className="flex flex-col divide-y divide-white/[0.05]">
        {games.map((code) => <Row key={code} code={code} name={get(code).name} saved={links[code]} onChange={onChange} />)}
      </ul>
    </Panel>
  );
}
