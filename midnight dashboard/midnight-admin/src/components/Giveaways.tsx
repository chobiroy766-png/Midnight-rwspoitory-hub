import { useState } from 'react';
import { PartyPopper, RefreshCw, Square } from 'lucide-react';
import { createGiveaway, endGiveaway, getDiscordChannels, getGiveaways } from '../api/client';
import { Avatar, EmptyState, ErrorState, Panel, RelTime, Skeleton, Spinner } from './ui/basics';
import { ChannelPicker } from './ui/Picker';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

const DURATIONS: [string, number][] = [['30 min', 30], ['1 hour', 60], ['1 day', 1440], ['3 days', 4320], ['1 week', 10080]];

export function Giveaways() {
  const st = useApi(getGiveaways, []);
  const channels = useApi(getDiscordChannels, []);
  const toast = useToast();
  const [prize, setPrize] = useState('');
  const [minutes, setMinutes] = useState(1440);
  const [winners, setWinners] = useState(1);
  const [channel, setChannel] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const start = async () => {
    if (!channel) return;
    setBusy('new');
    try {
      await createGiveaway({ prize: prize.trim(), minutes, winners, channel_id: channel });
      toast.success('Giveaway is live 🎉');
      setPrize('');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not start the giveaway');
    } finally {
      setBusy(null);
    }
  };
  const act = async (id: number, action: 'end' | 'reroll') => {
    setBusy(`${action}-${id}`);
    try {
      await endGiveaway(id, action);
      toast.success(action === 'end' ? 'Giveaway ended' : 'New winners picked');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not do that');
    } finally {
      setBusy(null);
    }
  };

  return (
    <Panel title="Giveaways" id="gw" className="w-full" actions={<span className="text-xs text-muted">Members join with one tap · /giveaway</span>}>
      <div className="flex flex-col gap-5">
        <div className="grid gap-3 rounded-2xl border border-white/[0.07] bg-black/15 p-4 lg:grid-cols-[1.4fr_1fr_auto_1fr_auto] lg:items-end">
          <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Prize
            <input className="input" maxLength={200} value={prize} onChange={(e) => setPrize(e.target.value)} placeholder="e.g. 1 free Levi carry" />
          </label>
          <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Runs for
            <select className="input" value={minutes} onChange={(e) => setMinutes(Number(e.target.value))}>{DURATIONS.map(([l, m]) => <option key={m} value={m}>{l}</option>)}</select>
          </label>
          <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Winners
            <input type="number" min={1} max={20} className="input tnum w-20" value={winners} onChange={(e) => setWinners(Math.max(1, Math.min(20, Number(e.target.value) || 1)))} />
          </label>
          <div className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]"><span>Channel</span>
            {channels.data ? <ChannelPicker id="gw-ch" channels={channels.data} value={channel} onChange={setChannel} /> : <Skeleton className="h-9" />}
          </div>
          <button type="button" className="btn btn-primary" onClick={start} disabled={busy === 'new' || prize.trim().length < 2 || !channel}>
            {busy === 'new' ? <Spinner /> : <PartyPopper className="h-4 w-4" />}Start
          </button>
        </div>
        {st.error && !st.data ? <ErrorState compact error={st.error} onRetry={st.reload} /> : !st.data ? <Skeleton className="h-24" /> : st.data.length === 0 ? (
          <EmptyState icon={<PartyPopper className="h-5 w-5" />} title="No giveaways yet" body="Switch giveaways on in Settings → Member fun, then start one here." className="py-6" />
        ) : (
          <ul className="grid gap-2.5 md:grid-cols-2">
            {st.data.map((g) => (
              <li key={g.id} className="flex flex-col gap-2.5 rounded-2xl border border-white/[0.07] bg-white/[0.03] p-3.5">
                <div className="flex items-start gap-3">
                  <span className="text-2xl leading-none">🎉</span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[14px] font-semibold text-white">{g.prize}</p>
                    <p className="text-[11px] text-muted">#{g.id}{g.channel_name ? ` · #${g.channel_name}` : ''} · {g.entries} entries · {g.winners} winner{g.winners === 1 ? '' : 's'}</p>
                  </div>
                  <span className={g.ended ? 'rounded-full bg-white/[0.07] px-2 py-0.5 text-[10.5px] text-muted' : 'rounded-full bg-st-open/15 px-2 py-0.5 text-[10.5px] font-semibold text-st-open'}>
                    {g.ended ? 'Ended' : <>ends <RelTime unix={g.ends_at} /></>}
                  </span>
                </div>
                {g.ended && (
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    {g.winners_list.length ? g.winners_list.map((u, i) => <span key={u?.id ?? i} className="inline-flex items-center gap-1.5 rounded-full bg-[#F1C45A]/15 px-2 py-0.5 text-[#F5D98A]"><Avatar user={u} size={16} />{u?.display_name ?? 'Unknown'}</span>)
                      : <span className="text-muted">Nobody joined</span>}
                  </div>
                )}
                <div className="flex gap-2">
                  {!g.ended && <button type="button" className="btn btn-xs" onClick={() => act(g.id, 'end')} disabled={busy === `end-${g.id}`}>{busy === `end-${g.id}` ? <Spinner className="h-3 w-3" /> : <Square className="h-3 w-3" />}End now</button>}
                  {g.ended && <button type="button" className="btn btn-xs" onClick={() => act(g.id, 'reroll')} disabled={busy === `reroll-${g.id}`}>{busy === `reroll-${g.id}` ? <Spinner className="h-3 w-3" /> : <RefreshCw className="h-3 w-3" />}Reroll</button>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Panel>
  );
}
