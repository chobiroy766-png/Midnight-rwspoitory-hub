import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Award, Gift, Shuffle } from 'lucide-react';
import { drawRaffle, getHotm, getRaffle, postHotm, setRafflePrize } from '../api/client';
import { Avatar, EmptyState, ErrorState, PageHeader, Panel, RelTime, Skeleton, Spinner } from '../components/ui/basics';
import { ConfirmDialog } from '../components/ui/overlays';
import { dateOnly, fmtNum, fmtRating } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';
import { Giveaways } from '../components/Giveaways';
import { BossPanel } from '../components/BossPanel';
import { ClaimsPanel } from '../components/ClaimsPanel';

const monthLabel = (m: string) => new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' }).format(new Date(`${m}-01T12:00:00Z`));

function Raffle() {
  const st = useApi(getRaffle, []);
  const toast = useToast();
  const [prize, setPrize] = useState('');
  const [saving, setSaving] = useState(false);
  const [drawing, setDrawing] = useState(false);
  const d = st.data;
  useEffect(() => { if (d) setPrize(d.round.prize ?? ''); }, [d?.round.id, d?.round.prize]);

  const savePrize = async () => {
    setSaving(true);
    try {
      await setRafflePrize(prize.trim());
      toast.success('Prize saved');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not save the prize');
    } finally {
      setSaving(false);
    }
  };
  const draw = async () => {
    try {
      const r = await drawRaffle(true);
      toast.success(`${r.winner?.display_name ?? 'Someone'} won!`, d?.channel_id ? 'The winner was posted in the report channel.' : 'Set a report channel to post winners automatically.');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not draw');
      throw e;
    }
  };

  if (st.error && !d) return <Panel title="Vouch raffle"><ErrorState error={st.error} onRetry={st.reload} compact /></Panel>;
  return (
    <Panel title="Vouch raffle" id="raffle" className="flex-[3_1_520px]" actions={<span className="text-xs text-muted">Every vouch is one entry · /raffle in Discord</span>}>
      {!d ? <Skeleton className="h-64" /> : (
        <div className="flex flex-col gap-5">
          <div className="grid gap-3 sm:grid-cols-3">
            {([['Entries this round', fmtNum(d.round.total_entries)], ['Members in it', fmtNum(d.round.people)], ['Round started', dateOnly(d.round.started_at)]] as const).map(([k, v]) => (
              <div key={k} className="rounded-xl border border-white/[0.06] bg-black/15 px-4 py-3"><p className="text-[11px] text-muted">{k}</p><p className="tnum text-lg font-bold">{v}</p></div>
            ))}
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <label className="flex min-w-[220px] flex-1 flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Prize for this round
              <input className="input" maxLength={120} value={prize} onChange={(e) => setPrize(e.target.value)} placeholder="e.g. 1 free carry, Nitro, Robux" />
            </label>
            <button type="button" className="btn" onClick={savePrize} disabled={saving || prize.trim() === (d.round.prize ?? '')}>{saving && <Spinner />}Save prize</button>
            <button type="button" className="btn btn-primary" onClick={() => setDrawing(true)} disabled={!d.round.total_entries}><Shuffle className="h-4 w-4" />Draw winner</button>
          </div>
          {d.entries.length === 0 ? <EmptyState icon={<Gift className="h-5 w-5" />} title="No entries yet" body="Members get an entry for every vouch they leave." className="py-6" /> : (
            <ol className="flex flex-col divide-y divide-white/[0.05] overflow-hidden rounded-xl border border-white/[0.06]">
              {d.entries.slice(0, 12).map((e, i) => (
                <li key={e.user?.id ?? i} className="flex items-center gap-3 px-3.5 py-2.5 text-sm">
                  <span className="tnum w-5 text-xs text-muted">{i + 1}</span>
                  <Avatar user={e.user} size={26} />
                  {e.user ? <Link to={`/users/${e.user.id}`} className="min-w-0 flex-1 truncate font-medium hover:underline">{e.user.display_name}</Link> : <span className="flex-1">Unknown</span>}
                  <span className="tnum font-semibold">{e.entries}</span>
                  <span className="tnum w-14 text-right text-xs text-muted">{Math.round(e.chance * 100)}%</span>
                </li>
              ))}
            </ol>
          )}
          {d.history.length > 0 && (
            <div>
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-muted">Past winners</p>
              <ul className="flex flex-col gap-1.5">
                {d.history.map((h) => (
                  <li key={h.id} className="flex flex-wrap items-center gap-2 text-sm">
                    <Avatar user={h.winner} size={22} />
                    <span className="font-medium">{h.winner?.display_name ?? 'Unknown'}</span>
                    <span className="text-xs text-muted">{h.prize ? `won ${h.prize}` : 'won'} · {h.entries ?? 0} entries · <RelTime unix={h.ended_at} /></span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
      <ConfirmDialog open={drawing} onClose={() => setDrawing(false)} onConfirm={draw} danger={false}
        title="Draw the raffle winner?" body="A random entry wins (more vouches = better odds). A new round starts right after." confirmLabel="Draw winner" />
    </Panel>
  );
}

function HelperOfMonth() {
  const st = useApi(getHotm, []);
  const toast = useToast();
  const [posting, setPosting] = useState(false);
  const d = st.data;
  const post = async () => {
    setPosting(true);
    try {
      await postHotm();
      toast.success('Helper of the month posted');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not post');
    } finally {
      setPosting(false);
    }
  };
  return (
    <Panel title="Helper of the month" id="hotm" className="flex-[2_1_340px]" actions={<span className="text-xs text-muted">Posted on the 1st</span>}>
      {st.error && !d ? <ErrorState error={st.error} onRetry={st.reload} compact /> : !d ? <Skeleton className="h-48" /> : (
        <div className="flex flex-col gap-4">
          {d.candidate ? (
            <div className="flex items-center gap-3 rounded-xl border border-white/[0.06] bg-black/15 p-3.5">
              <Avatar user={d.candidate.helper} size={44} helper />
              <div className="min-w-0 flex-1">
                <p className="text-[11px] text-muted">{monthLabel(d.candidate.month)}</p>
                <p className="truncate font-semibold">{d.candidate.helper?.display_name ?? 'Unknown'}</p>
                <p className="text-xs text-muted">{d.candidate.vouches} vouches · {fmtRating(d.candidate.average)}★</p>
              </div>
              <button type="button" className="btn btn-sm btn-primary" onClick={post} disabled={posting || !d.channel_id} title={d.channel_id ? undefined : 'Set a report channel first'}>
                {posting ? <Spinner /> : <Award className="h-3.5 w-3.5" />}Post now
              </button>
            </div>
          ) : <EmptyState icon={<Award className="h-5 w-5" />} title="No vouches last month" className="py-6" />}
          {d.history.length > 0 && (
            <ul className="flex flex-col gap-2">
              {d.history.map((h) => (
                <li key={h.month} className="flex items-center gap-2.5 text-sm">
                  <Avatar user={h.helper} size={24} helper />
                  <span className="flex-1 truncate font-medium">{h.helper?.display_name ?? 'Unknown'}</span>
                  <span className="text-xs text-muted">{monthLabel(h.month)} · {h.vouches} vouches</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Panel>
  );
}

export default function Rewards() {
  return (
    <>
      <PageHeader title="Rewards" subtitle="The monthly vouch raffle, helper of the month, giveaways, the boss fight and chat commands like ?christmasMonth." />
      <div className="flex flex-wrap items-start gap-4">
        <Raffle />
        <HelperOfMonth />
        <BossPanel />
        <Giveaways />
        <ClaimsPanel />
      </div>
    </>
  );
}
