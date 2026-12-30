import { useMemo, useState } from 'react';
import { CheckCircle2, ExternalLink, Megaphone, RefreshCw, Send, Sparkles } from 'lucide-react';
import { getAnnouncements, getDiscordChannels, getDiscordRoles, editUpdate, getUpdates, postUpdate, sendAnnouncement, updateBannerUrl } from '../api/client';
import type { UpdatePost } from '../api/types';
import { ConfirmDialog } from '../components/ui/overlays';
import { ChannelPicker, RolePicker } from '../components/ui/Picker';
import { AsyncBlock, Avatar, EmptyState, PageHeader, Panel, RelTime, Skeleton, Spinner } from '../components/ui/basics';
import { cn } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

const COLORS = ['#EE5D61', '#64D2FF', '#FFC42E', '#5ED39B', '#5865F2', '#F47FFF'];

function rich(text: string) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) => (part.startsWith('**') && part.endsWith('**') ? <b key={i}>{part.slice(2, -2)}</b> : part));
}

function UpdatePosts() {
  const st = useApi(getUpdates, []);
  const toast = useToast();
  const [confirm, setConfirm] = useState<UpdatePost | null>(null);
  const post = async (u: UpdatePost) => {
    try {
      await postUpdate(u.version);
      toast.success(`Update ${u.version} posted`, 'Members with the announcement role were pinged.');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not post the update');
      throw e;
    }
  };
  const refresh = async (u: UpdatePost) => {
    try {
      await editUpdate(u.version);
      toast.success(`Update ${u.version} refreshed`, 'The post in Discord now shows the latest text. Nobody was pinged.');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not update the post');
    }
  };
  const d = st.data;
  return (
    <Panel title="Update posts for members" id="updates" actions={d && (
      <span className="text-xs text-muted">{d.channel_id ? 'Posted automatically after each update' : 'Set the update channel in Settings → Community'}</span>
    )}>
      {!d ? <Skeleton className="h-48" /> : d.updates.length === 0 ? <EmptyState icon={<Sparkles className="h-5 w-5" />} title="No updates yet" /> : (
        <div className="flex flex-col gap-4">
          {d.updates.map((u, i) => (
            <article key={u.version} className="overflow-hidden rounded-2xl border border-white/[0.08] bg-black/15">
              <img src={updateBannerUrl(u.version)} alt={`Banner for update ${u.version}`} className="aspect-[1200/420] w-full object-cover" loading="lazy" />
              <div className="flex flex-col gap-3 p-4 sm:p-5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-brand/20 px-2 py-0.5 text-[11px] font-bold text-brand-soft">v{u.version}</span>
                  {i === 0 && <span className="rounded-full bg-st-open/15 px-2 py-0.5 text-[11px] font-semibold text-st-open">Latest</span>}
                  <h3 className="flex-1 text-base font-semibold">{u.title}</h3>
                  {u.posted_at
                    ? <span className="inline-flex items-center gap-1.5 text-xs text-st-open"><CheckCircle2 className="h-3.5 w-3.5" />Posted <RelTime unix={u.posted_at} /></span>
                    : <span className="text-xs text-st-progress">Not posted yet</span>}
                  {u.url && <a href={u.url} target="_blank" rel="noreferrer" className="btn btn-xs">Open <ExternalLink className="h-3 w-3" /></a>}
                  {u.posted_at && <button type="button" className="btn btn-xs" onClick={() => refresh(u)} title="Change the existing post without pinging again">Update post</button>}
                  <button type="button" className="btn btn-xs" onClick={() => setConfirm(u)} disabled={!d.channel_id}>
                    {u.posted_at ? <><RefreshCw className="h-3 w-3" />Post again</> : <><Send className="h-3 w-3" />Post now</>}
                  </button>
                </div>
                <p className="text-sm text-[#C5CCDB]">{u.intro}</p>
                <div className="grid gap-2 md:grid-cols-2">
                  {u.sections.map((sec) => (
                    <div key={sec.title} className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3.5 py-3">
                      <p className="text-sm font-semibold">{sec.title}</p>
                      <ul className="mt-1.5 flex flex-col gap-1">
                        {sec.points.map((p) => <li key={p} className="flex gap-2 text-xs text-muted"><CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-st-open" /><span>{p.replace(/\*\*/g, '').replace(/`/g, '')}</span></li>)}
                      </ul>
                    </div>
                  ))}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
      <ConfirmDialog
        open={!!confirm}
        onClose={() => setConfirm(null)}
        onConfirm={() => post(confirm!)}
        title={`Post update ${confirm?.version ?? ''}?`}
        body={confirm?.posted_at ? 'This update was already posted. Members get pinged again.' : 'The post goes to the update channel and pings the announcement role.'}
        confirmLabel={confirm?.posted_at ? 'Post again' : 'Post update'}
        danger={false}
      />
    </Panel>
  );
}

export default function Announcements() {
  const channels = useApi(getDiscordChannels, []);
  const roles = useApi(getDiscordRoles, []);
  const history = useApi(getAnnouncements, []);
  const toast = useToast();
  const [channel, setChannel] = useState('');
  const [role, setRole] = useState('');
  const [color, setColor] = useState('#EE5D61');
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [sending, setSending] = useState(false);
  const textChannels = useMemo(() => (channels.data ?? []).filter((c) => c.type === 'text'), [channels.data]);
  const roleName = roles.data?.find((r) => r.id === role)?.name;
  const valid = channel && title.trim() && body.trim();

  const send = async () => {
    if (!valid || sending) return;
    setSending(true);
    try {
      await sendAnnouncement({ channel_id: channel, title: title.trim(), body: body.trim(), color, ping_role_id: role || null });
      toast.success('Announcement posted', `#${textChannels.find((c) => c.id === channel)?.name}`);
      setTitle('');
      setBody('');
      history.reload();
    } catch (e) {
      toast.apiError(e, 'Could not post');
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <PageHeader title="Announcements" subtitle="Update posts for members and your own announcements. Same as /announce in Discord." />
      <UpdatePosts />
      <div className="grid gap-4 xl:grid-cols-[1fr_440px]">
        <Panel title="Compose" id="compose">
          <div className="flex flex-col gap-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]"><label htmlFor="an-ch">Channel</label>
                {channels.data ? <ChannelPicker id="an-ch" channels={channels.data} value={channel || null} onChange={(v) => setChannel(v ?? '')} /> : <Skeleton className="h-9" />}
              </div>
              <div className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]"><label htmlFor="an-role">Ping a role (optional)</label>
                {roles.data ? <RolePicker id="an-role" roles={roles.data} value={role || null} onChange={(v) => setRole(v ?? '')} /> : <Skeleton className="h-9" />}
              </div>
            </div>
            <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Title
              <input className="input" maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. New game: Anime Adventures" />
            </label>
            <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Message
              <textarea className="input min-h-[160px] resize-y" maxLength={3000} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Write your announcement. **Bold** works like in Discord." />
              <span className="tnum self-end text-[10px] text-muted">{body.length} / 3000</span>
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-[#C5CCDB]">Accent</span>
              {COLORS.map((c) => (
                <button key={c} type="button" aria-label={`Color ${c}`} onClick={() => setColor(c)}
                  className={cn('h-7 w-7 rounded-full border-2 transition', color === c ? 'scale-110 border-white' : 'border-transparent opacity-70 hover:opacity-100')} style={{ background: c }} />
              ))}
              <input type="color" aria-label="Custom color" className="h-7 w-9 cursor-pointer rounded-md border border-white/10 bg-transparent" value={color} onChange={(e) => setColor(e.target.value.toUpperCase())} />
              <div className="flex-1" />
              <button type="button" className="btn btn-primary" onClick={send} disabled={!valid || sending}>{sending ? <Spinner /> : <Send className="h-4 w-4" />}Post announcement</button>
            </div>
          </div>
        </Panel>

        <Panel title="Preview" id="preview">
          <div className="rounded-xl bg-[#313338] p-4 font-sans text-[#DBDEE1]">
            <div className="flex gap-3">
              <img src="/logo.png" alt="" className="h-10 w-10 shrink-0 rounded-full" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-white">midnight <span className="ml-1 rounded bg-[#5865F2] px-1 py-px align-middle text-[10px] font-semibold">APP</span></p>
                {roleName && <p className="mt-1 text-sm"><span className="rounded bg-[#5865F2]/30 px-1 text-[#C9CDFB]">@{roleName}</span></p>}
                <div className="mt-1.5 rounded-lg border-l-4 bg-[#2B2D31] p-3.5" style={{ borderColor: color }}>
                  <p className="text-[17px] font-bold leading-snug text-white">{title || 'Your title'}</p>
                  <div className="my-2.5 h-px bg-white/10" />
                  <p className="whitespace-pre-wrap break-words text-sm leading-relaxed">{body ? rich(body) : <span className="text-[#949BA4]">Your message appears here.</span>}</p>
                  <p className="mt-3 text-[11px] text-[#949BA4]">Midnight Carry Bot · MCB</p>
                </div>
              </div>
            </div>
          </div>
        </Panel>
      </div>

      <Panel title="Sent announcements" id="history" bodyClass="p-0 sm:px-0">
        <AsyncBlock
          state={history}
          skeleton={<div className="p-4"><Skeleton className="h-24" /></div>}
          empty={(d) => (d.length === 0 ? <EmptyState icon={<Megaphone className="h-5 w-5" />} title="Nothing posted yet" /> : null)}
        >
          {(d) => (
            <ul className="divide-y divide-white/[0.05]">
              {d.map((a) => (
                <li key={a.id} className="flex items-start gap-3 px-4 py-3 sm:px-5">
                  <span className="mt-1 h-8 w-1 shrink-0 rounded-full" style={{ background: a.color ?? '#EE5D61' }} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold">{a.title}</p>
                    <p className="line-clamp-2 text-xs text-muted">{a.body}</p>
                    <p className="mt-1 flex items-center gap-1.5 text-[11px] text-muted">
                      {a.author && <Avatar user={a.author} size={16} />}{a.author?.display_name ?? 'Unknown'} · #{a.channel_name ?? a.channel_id} · <RelTime unix={a.created_at} />
                    </p>
                  </div>
                  {a.url && <a href={a.url} target="_blank" rel="noreferrer" className="btn btn-xs">Open <ExternalLink className="h-3 w-3" /></a>}
                </li>
              ))}
            </ul>
          )}
        </AsyncBlock>
      </Panel>
    </>
  );
}
